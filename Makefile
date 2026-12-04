PYTHON ?= python3
XBE    := baserom/default.xbe
DDK    ?= ddk
XBSDB  := build/XbSymbolDatabase
XBSDB_URL := https://github.com/Cxbx-Reloaded/XbSymbolDatabase.git

XBSDB_CLI := $(XBSDB)/build/projects/cli/XbSymbolDatabaseCLI

.PHONY: all check info xdk xdk-cli disasm verify progress extract luadoc platform debug-xbe retail clean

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
	$(PYTHON) -I tools/xdksig.py $(XBE) $(XBSDB) -o build/xdk_symbols.txt \
		$(if $(wildcard build/xbsdb_cli.txt),--cli-output build/xbsdb_cli.txt)

# Optional: build and run XbSymbolDatabase's own scanner for extra names
# (globals and cross-referenced functions), then merge them.
$(XBSDB_CLI): $(XBSDB)
	cmake -S $(XBSDB) -B $(XBSDB)/build -DCMAKE_BUILD_TYPE=Release
	cmake --build $(XBSDB)/build --target XbSymbolDatabaseCLI -j8

xdk-cli: $(XBSDB_CLI)
	$(XBSDB_CLI) $(XBE) > build/xbsdb_cli.txt
	$(MAKE) xdk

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

platform:
	$(PYTHON) tools/api_surface.py asm docs/PLATFORM.md

# Developer-mode copy of the executable (see docs/DEBUG.md); DEVKIT=1 for the experimental devkit patch
debug-xbe: check
	$(PYTHON) tools/patch_debug.py $(XBE) $(if $(DEVKIT),--devkit) \
		$(if $(wildcard $(DDK)/Debug.xml),--debug-xml $(DDK)/Debug.xml) $(DEBUGSET) -o build/default_debug.xbe

# Retail-kernel conversion + shareable .bps (DEBUGXML=1 also reads Debug.xml); see docs/DEBUG.md
retail: check
	$(PYTHON) tools/make_retail.py $(XBE) $(if $(DEBUGXML),--debug-xml) -o build/default_retail.xbe --bps build/dkra_retail.bps

clean:
	rm -rf asm build/xdk_symbols.txt
