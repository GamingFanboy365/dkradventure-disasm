#!/usr/bin/env python3
"""Write docs/LUA_API.md from asm/lua_bindings.csv.

    python3 tools/luadoc.py [--scripts extracted/] [-o docs/LUA_API.md]

With --scripts, every .lua file below that folder is scanned and each engine
binding is marked as used or unused by the shipped scripts.
"""
import argparse
import csv
import os
import re
from collections import OrderedDict

STD = {"base", "coroutine", "debug", "math", "string", "table"}

# from the handlers' "Class::Method:" error strings
CPP_CLASSES = {
    "Game": "cGameModule", "HUD": "cHUDModule", "Mission": "cMissionModule",
    "Ruler": "cRulerModule", "Cutscene": "cCutsceneModule",
    "Agent": "cAgentProxy", "Vehicle": "cVehicleProxy", "Trigger": "cTriggerProxy",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="asm/lua_bindings.csv")
    ap.add_argument("--scripts")
    ap.add_argument("-o", "--out", default="docs/LUA_API.md")
    a = ap.parse_args()

    rows = list(csv.DictReader(open(a.csv)))
    src = ""
    if a.scripts:
        for d, _, files in os.walk(a.scripts):
            for f in files:
                if f.lower().endswith(".lua"):
                    src += open(os.path.join(d, f), errors="replace").read() + "\n"

    libs = OrderedDict()
    for r in rows:
        libs.setdefault(r["library"], []).append(r)

    methods = {r["library"] for r in rows if r.get("kind") == "method"}

    def used(lib, fn):
        if not src:
            return None
        if lib == "Camera" or lib in methods:
            pat = r":\s*%s\b" % re.escape(fn) if lib in methods else r"[:.]\s*%s\b" % re.escape(fn)
        else:
            pat = r"\b%s\s*[.:]\s*%s\b" % (re.escape(lib), re.escape(fn))
        return bool(re.search(pat, src))

    out = ["# Lua scripting API", "",
           "The engine embeds **Lua 5.0** (compiled with `float` numbers). Level",
           "scripts (`Worlds/<World>/<World>Script.lua`, `Mission1/*.lua`,",
           "`Worlds/Generic/GameLib.lua`) drive the demo through the libraries below.",
           "They were recovered from the `luaL_reg` tables in `.rdata`",
           "(`tools/disasm.py` → `asm/lua_bindings.csv`).", "",
           "Each engine library is registered by `LuaRegister_<Lib>`. Every entry",
           "becomes a closure around `LuaDispatch_<Lib>`, which reads its upvalue",
           "index and calls the handler from the table.", ""]
    if src:
        out += ["✔ = called by at least one script shipped on the disc. "
                "Unmarked bindings are never used by the demo.", ""]
    out += ["Script objects (`Vehicle`, `Agent`, `Trigger`) use a second mechanism.",
            "Each class has a table of 16-byte entries (name, member-function",
            "pointer), which C++ static initialisers fill in at startup.",
            "`LuaClass_<Class>__thunk` checks that a method was called with `self`",
            "(`obj:Method()`, not `obj.Method()`), then calls through the table.",
            "Methods shared by all three classes (radar and position helpers) live",
            "in the common proxy base and are named `Lua_ObjectProxy_*`. The",
            "`Player` object in scripts is an `Agent`. "
            "Method usage is matched by `:Method`, so a ✔ means some script calls a "
            "method of that name on some object.", ""]

    out += ["Behind each script name is a C++ class, named by the handlers' own "
            "error strings (`Class::Method: ...`):", "",
            "| Script name | C++ class |", "|---|---|"]
    out += [f"| `{k}` | `{v}` |" for k, v in CPP_CLASSES.items()]
    out.append("")

    eng = [l for l in libs if l not in STD and l not in methods]
    eng += [l for l in libs if l in methods]
    summary = []
    for lib in eng:
        fs = libs[lib]
        kind = "methods" if lib in methods else "functions"
        out.append(f"## {lib}  ({len(fs)} {kind})")
        out.append("")
        out.append("| Function | Handler | Address | Used |" if src else "| Function | Handler | Address |")
        out.append("|---|---|---|---|" if src else "|---|---|---|")
        n_used = 0
        for r in fs:
            u = used(lib, r["function"])
            n_used += bool(u)
            mark = (" ✔ |" if u else "  |") if src else ""
            sep = ":" if lib in methods else "."
            out.append(f"| `{lib}{sep}{r['function']}` | `{r['symbol']}` | `{r['address']}` |{mark}")
        out.append("")
        summary.append((lib, n_used, len(fs)))
    if src:
        tot_u = sum(u for _, u, _ in summary)
        tot = sum(t for _, _, t in summary)
        out.insert(14, f"Scripts on the disc use **{tot_u} of {tot}** engine bindings "
                       "(library functions and object methods).")
        out.insert(15, "")
    out.append("## Standard libraries")
    out.append("")
    for lib in libs:
        if lib in STD:
            out.append(f"- **{lib}** ({len(libs[lib])}): " + ", ".join(f"`{r['function']}`" for r in libs[lib]))
    out.append("")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    open(a.out, "w").write("\n".join(out))
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
