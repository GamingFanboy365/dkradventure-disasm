PYTHON ?= python3
XBE    := baserom/default.xbe
DDK    ?= ddk
XBSDB  := build/XbSymbolDatabase
XBSDB_URL := https://github.com/Cxbx-Reloaded/XbSymbolDatabase.git

.PHONY: all check info xdk disasm verify progress extract luadoc clean

ifdef NOXDK
all: check disasm verify progress
else
all: check xdk disasm verify progress
endif

check:
	@cd baserom && sha1sum -c default.xbe.sha1

info:
	$(PYTHON) tools/xbe.py $(XBE)

$(XBSDB):
	git clone --depth 1 $(XBSDB_URL) $(XBSDB)

# Signature files are parsed as data only; nothing from the clone is built or run.
xdk: $(XBSDB)
	$(PYTHON) -I tools/xdksig.py $(XBE) $(XBSDB) -o build/xdk_symbols.txt

disasm: check
	$(PYTHON) tools/disasm.py $(XBE) -o asm

verify:
	$(PYTHON) tools/verify.py $(XBE) asm

progress:
	$(PYTHON) tools/progress.py asm --readme

extract:
	@for a in archive nrhino srhino; do \
		$(PYTHON) tools/archive.py extract $(DDK)/$$a.bin extracted/$$a; done

luadoc:
	$(PYTHON) tools/luadoc.py $(if $(wildcard extracted),--scripts extracted)

clean:
	rm -rf asm build/xdk_symbols.txt
