PYTHON ?= python3
XBE    := baserom/default.xbe
DDK    ?= ddk

.PHONY: all check info disasm verify extract clean

all: check disasm verify

check:
	@cd baserom && sha1sum -c default.xbe.sha1

info:
	$(PYTHON) tools/xbe.py $(XBE)

disasm: check
	$(PYTHON) tools/disasm.py $(XBE) -o asm

verify:
	$(PYTHON) tools/verify.py $(XBE) asm

extract:
	@for a in archive nrhino srhino; do \
		$(PYTHON) tools/archive.py extract $(DDK)/$$a.bin extracted/$$a; done

clean:
	rm -rf asm build
