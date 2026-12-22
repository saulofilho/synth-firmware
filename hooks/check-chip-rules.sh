#!/bin/sh
# check-chip-rules.sh: advisory lint for the FM-1 (JieLi AC791N) chip rules.
# These are prompts, not verdicts: ./build.sh is the authority. The patterns read one file at a time and know no
# types from other files, so a clean answer is not a proof. What they look for:
#   - double, and float unless the build turns the chip's FPU on (-mfprev1 in the project's build.py);
#   - a 64-bit DIVISOR (64 / 32 is one instruction; 64 / 64 needs __udivdi3, which is not linked);
#   - a constant in the chip-ROM range 0xFFC00000..0xFFCFFFFF.
#
# Modes:
#   check-chip-rules.sh <path>   scan a file or dir (default firmware/src), print findings
#   check-chip-rules.sh --hook   PostToolUse: read the tool JSON on stdin, lint the edited file only, and emit
#                                additionalContext if anything looks off, or if a firmware file was not checked.
# FM1_FPU=1 or FM1_FPU=0 overrides what build.py says. Never fails the tool: always exits 0.
set -u

is_source() { case "$1" in *.c|*.h|*.cc|*.cpp|*.cxx|*.hpp) return 0 ;; esac; return 1; }

# Host and web files compile for a real CPU: the device rules do not apply. By file name, or a web/ or host/ folder
# inside the firmware folder; never by a folder above it.
is_host() {
  case "${1##*/}" in *web*|host.*) return 0 ;; esac
  case "${1##*firmware/}" in web/*|host/*|*/web/*|*/host/*) return 0 ;; esac
  return 1
}

# Does the project that holds $1 compile with the FPU? Looks for -mfprev1 in the nearest build.py above it.
has_fpu() {
  [ -n "${FM1_FPU:-}" ] && { [ "$FM1_FPU" = 1 ]; return; }
  d=$(cd "$(dirname "$1")" 2>/dev/null && pwd) || return 1
  while :; do
    for b in "$d/tools/build.py" "$d/build.py"; do
      [ -f "$b" ] && { sed 's/#.*//' "$b" | grep -q -e '-mfprev1'; return; }
    done
    [ "$d" = / ] || [ -z "$d" ] && return 1
    d=$(dirname "$d")
  done
}

# $1 = file, $2 = mode ("full" keeps the code line, "terse" omits it), $3 = 1 when the FPU is on
scan_file() {
  [ -f "$1" ] || return 0
  is_host "$1" && return 0
  FN="$1" awk -v mode="$2" -v fpu="$3" '
    BEGIN {
      FN = ENVIRON["FN"]
      ID = "[A-Za-z_][A-Za-z0-9_]*"
      T64 = "(u?int64_t|[us]64|((un)?signed +)?long +long( +(un)?signed)?( +int)?)"
      T32 = "(u?int(8|16|32)_t|[us](8|16|32)|unsigned( +(int|short|char|long))?|(signed +)?(int|short|char|long))"
    }
    # the code of a line: comments gone, strings and characters empty
    function code(s,   o, i, c, n, q) {
      o = ""; n = length(s)
      for (i = 1; i <= n; i++) {
        c = substr(s, i, 1)
        if (inblock) { if (c == "*" && substr(s, i + 1, 1) == "/") { inblock = 0; i++; o = o " " } }
        else if (c == "/" && substr(s, i + 1, 1) == "*") { inblock = 1; i++ }
        else if (c == "/" && substr(s, i + 1, 1) == "/") break
        else if (c == "\"" || (c == "\047" && substr(s, i - 1, 1) !~ /[0-9A-Fa-f]/)) {
          q = c
          for (i++; i <= n && substr(s, i, 1) != q; i++) if (substr(s, i, 1) == "\\") i++
          o = o q q
        } else o = o c
      }
      return o
    }
    function has_type(s, T) { return s ~ ("(^|[^A-Za-z0-9_])" T "([^A-Za-z0-9_]|$)") }
    # remember the names a line declares: kind 64 or 32
    function declare(s, T, kind,   rest, name, first, param) {
      while (match(s, "(^|[^A-Za-z0-9_])" T "[ *]+" ID)) {
        param = (substr(s, 1, RSTART) ~ /\([^()]*$/)
        rest = substr(s, RSTART, RLENGTH); s = substr(s, RSTART + RLENGTH)
        match(rest, ID "$"); name = substr(rest, RSTART); first = 1
        for (;;) {
          if (first || s ~ /^ *([=;,\[]|$)/) note(name, kind, param)
          first = 0
          if (param) break
          sub(/^[^,;()]*(\([^()]*(\([^()]*(\([^()]*\)[^()]*)*\)[^()]*)*\)[^,;()]*)*/, "", s)   # an initialiser
          if (!match(s, "^, *[*]* *" ID)) break
          rest = substr(s, 1, RLENGTH); s = substr(s, RLENGTH + 1)
          match(rest, ID "$"); name = substr(rest, RSTART)
        }
      }
    }
    function note(name, kind, param) {
      if (instruct) { if (kind == 64) field[name] = 1 }
      else if (depth > 0 || param) loc[name] = kind
      else glob[name] = kind
    }
    function wide(name) { return (name in loc) ? loc[name] == 64 : glob[name] == 64 }
    function group(s,   i, d, c) {                       # "(...)" at the start of s, or all of s
      for (i = 1; i <= length(s); i++) {
        c = substr(s, i, 1); if (c == "(") d++
        if (c == ")" && --d == 0) return substr(s, 1, i)
      }
      return s
    }
    # does an expression have 64 bits, by the names in it
    function wide_in(s,   w, member) {
      if (has_type(s, T64) && s ~ /\) *[^ )].*[-+*<]/) return 1
      while (match(s, "([.]|->)? *" ID)) {
        w = substr(s, RSTART, RLENGTH); s = substr(s, RSTART + RLENGTH)
        member = (w ~ /^([.]|->)/); sub(/^([.]|->)? */, "", w)
        if (member ? (w in field) : (s !~ /^ *([.]|->)/ && wide(w))) return 1
      }
      return 0
    }
    function wide_divisor(s,   g, w) {                    # s: what follows / or %
      for (;;) {
        sub(/^[ =~!+-]+/, "", s)
        if (match(s, "^\\( *(const +)?" T32 " *\\)")) return 0
        if (match(s, "^\\( *(const +)?" T64 " *\\)")) { s = substr(s, RLENGTH + 1); continue }
        break
      }
      if (substr(s, 1, 1) == "(") return wide_in(group(s))
      if (!match(s, "^" ID)) return 0
      w = substr(s, 1, RLENGTH); s = substr(s, RLENGTH + 1)
      while (match(s, "^(\\[[^]]*\\]|(\\.|->)" ID ")")) {
        g = substr(s, 1, RLENGTH); s = substr(s, RLENGTH + 1)
        if (g !~ /^\[/) { sub(/^(\.|->)/, "", g); w = g; member = 1 }
      }
      g = member ? (w in field) : wide(w); member = 0
      return g
    }
    function div64(s) {
      while (match(s, /[\/%]/)) {
        s = substr(s, RSTART + 1)
        if (s ~ /^[ =]*$/) { carry = "/ "; return 0 }     # the divisor is on the next line
        if (wide_divisor(s)) return 1
      }
      return 0
    }
    function floats(s,   lit) {
      # (int)(0.707 * 32768): a number the compiler works out itself
      gsub("\\( *" T32 " *\\) *\\(( *\\( *(float|double) *\\))?[-+*/0-9.eEfF ()]*\\)", " 0 ", s)
      if (has_type(s, "double")) return "double (no soft-float is linked, FPU or not; use fixed point)"
      if (!fpu && has_type(s, "float")) return "float (this build has no FPU flags; use Q15/Q12 fixed point)"
      if (s !~ /[A-Za-z_][A-Za-z_]/) return ""             # a row of a table: its declaration has the type
      while (match(s, /[A-Za-z0-9_.]+([eE][-+][0-9]+[fF]?)?/)) {
        lit = substr(s, RSTART, RLENGTH); s = substr(s, RSTART + RLENGTH)
        if (lit !~ /^([0-9]+[.][0-9]*|[.][0-9]+|[0-9]+[eE][-+]?[0-9])([eE][-+]?[0-9]+)?[0-9]*[fF]?$/) continue
        if (lit !~ /[fF]$/) return "double literal (no soft-float is linked; use fixed point" (fpu ? ", or an f suffix)" : ")")
        if (!fpu) return "float literal (this build has no FPU flags; use Q15/Q12 fixed point)"
      }
      return ""
    }
    function rom(s,   t, v, a, n) {
      if (tolower(s) ~ /(^|[^0-9a-z_])0x0*ffc[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]([^0-9a-f]|$)/) return 1
      while (match(s, /\(?-[0-9]+\)?( *(<<|\*) *[0-9]+)?/)) {
        t = substr(s, RSTART, RLENGTH); s = substr(s, RSTART + RLENGTH)
        gsub(/[() ]/, "", t); v = t + 0
        n = split(t, a, /<<|\*/)
        if (n == 2) v = (t ~ /</) ? v * 2 ^ a[2] : v * a[2]
        if (v >= -4194304 && v < -3145728) return 1
      }
      return 0
    }
    {
      line = carry code($0); carry = ""
      if (line ~ /^[ \t]*#/) {
        if (line ~ /^[ \t]*# *define/) {
          name = line; sub(/^[ \t]*# *define +/, "", name); body = name
          match(name, "^" ID); name = substr(name, 1, RLENGTH); body = substr(body, RLENGTH + 1)
          if (wide_in(body)) glob[name] = 64
        } else line = ""
      }
      if (depth == 0 && line ~ /(^|[^A-Za-z0-9_])(struct|union)([^A-Za-z0-9_]|$)/ && line ~ /[{]/ && line !~ /=.*[{]/) instruct = 1
      declare(line, T64, 64); declare(line, T32, 32)
      hit = floats(line)
      if (hit == "" && div64(line)) hit = "64-bit divisor (needs __udivdi3; 64 / 32 is one instruction: cast the divisor to 32 bits)"
      if (hit == "" && rom(line)) hit = "constant in the chip-ROM range 0xFFCxxxxx (the build rejects it)"
      if (hit != "") {
        if (mode == "full") printf("  %s:%d  %s\n      %s\n", FN, NR, hit, $0)
        else                printf("%s:%d %s; ", FN, NR, hit)
      }
      o = gsub(/[{]/, "{", line); c = gsub(/[}]/, "}", line); depth += o - c
      if (depth <= 0) { depth = 0; if (c || line ~ /; *$/) { split("", loc); instruct = 0 } }
    }
  ' "$1"
}

scan_path() {
  if has_fpu "$1/."; then fpu=1; else fpu=0; fi
  if [ -f "$1" ]; then scan_file "$1" full "$fpu"
  elif [ -d "$1" ]; then
    find "$1" \( -name '*.c' -o -name '*.h' -o -name '*.cc' -o -name '*.cpp' -o -name '*.cxx' -o -name '*.hpp' \) -type f 2>/dev/null |
      sort | while IFS= read -r f; do scan_file "$f" full "$fpu"; done
  fi
}

say() {   # one line of additionalContext, escaped for JSON
  printf '%s' "$1" | tr '\n\t' '  ' | sed 's/\\/\\\\/g; s/"/\\"/g; s/^/{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"/; s/$/"}}/'
  echo
}

if [ "${1:-}" = "--hook" ]; then
  # the "file_path" string of the tool JSON, with \" and \\ undone
  file=$(tr '\n' ' ' | sed -nE 's/^.*[{,] *"file_path" *: *"(([^"\\]|\\.)*)".*/\1/p' | sed -E 's/\\(["\\/])/\1/g')
  is_source "$file" || exit 0
  case "$file" in *firmware*) : ;; *) exit 0 ;; esac
  if is_host "$file"; then
    say "FM-1 chip-rule check: $file was not checked (host or web build, where the device rules do not apply)."
    exit 0
  fi
  if has_fpu "$file"; then fpu=1; else fpu=0; fi
  findings=$(scan_file "$file" terse "$fpu")
  [ -n "$findings" ] && say "FM-1 chip-rule check on $file: $findings(review each; the build is the authority). See the synth-firmware skill, chip-rules.md."
  exit 0
fi

# direct mode
target="${1:-firmware/src}"
out=$(scan_path "$target")
if [ -n "$out" ]; then
  echo "FM-1 chip-rule check: possible issues in $target:"
  echo "$out"
  echo "Review each. ./build.sh is the authority."
else
  echo "FM-1 chip-rule check: nothing found in $target (host and web files are not checked). ./build.sh is the authority."
fi
exit 0
