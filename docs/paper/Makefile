# This paper, built with paper-kit (github.com/saulofilho/paper-kit).
#   make        figures -> index.html -> synth-firmware-paper.pdf, then the checks: every decimal has a source,
#               no page leaves blank space.
#   make pages  renders the pages to PNG in build/pages to look at them.
KIT ?= ../../../paper-kit
ROOT = ../..
# Files that hold the numbers the text quotes (test logs, constants, a changelog), relative to this folder:
SOURCES = data/measurements.json device-notes.txt

paper:
	python3 paper_figures.py
	node $(KIT)/tools/build.mjs paper.src.html
	node $(KIT)/tools/paper-pdf.mjs index.html synth-firmware-paper.pdf
	node $(KIT)/tools/check-numbers.mjs index.html $(addprefix --source ,$(SOURCES))
	node $(KIT)/tools/pdf-pages.mjs synth-firmware-paper.pdf --gaps

pages:
	node $(KIT)/tools/pdf-pages.mjs synth-firmware-paper.pdf build/pages 1.4

.PHONY: paper pages
