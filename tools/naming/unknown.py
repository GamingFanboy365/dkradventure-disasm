# unknown.py ASMDIR XBE: classify the code-section bytes that are neither decoded instructions nor
# labelled data (the progress table's "unknown" bytes). Prints symbols.txt lines on stdout and
# data_ranges.txt lines on stderr:
#   - a run that starts with dword pointers into the same section is a jump/pointer table (data);
#   - the rest is code when it decodes cleanly into ordinary instructions (unreached code: a
#     function start is forced there, named UnreachedCode_ADDR), otherwise data (CodeSecData_ADDR).
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import xbe, progress
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
A, X = sys.argv[1], xbe.parse(sys.argv[2])
cs = Cs(CS_ARCH_X86, CS_MODE_32)
ODD = {'in', 'out', 'insb', 'insd', 'outsb', 'outsd', 'hlt', 'arpl', 'bound', 'les', 'lds', 'aaa', 'aas',
       'daa', 'das', 'aad', 'aam', 'into', 'iretd', 'cli', 'sti', 'sahf', 'lahf', 'salc', 'xlatb', 'pushal',
       'popal', 'retf', 'ljmp', 'lcall', 'icebp', 'loopne', 'loope', 'jecxz',
       'int1', 'ud2', 'enter', 'sldt', 'str', 'lar', 'lsl', 'clts', 'invd', 'wbinvd', 'rdmsr', 'wrmsr'}
def runs():
    out = []
    for sec in ['.text'] + progress.LIB_SECTIONS:
        fn = os.path.join(A, sec.lstrip('.').lower() + '.s')
        in_data = False
        for line in open(fn):
            line = line.rstrip('\n')
            if line.startswith('glabel '):
                in_data = False
                continue
            lm = progress.LABEL.match(line)
            if lm:
                in_data = not lm.group(1).startswith('loc_')
                continue
            m = progress.LINE.match(line)
            if not m:
                continue
            raw, op = m.group(1).split(), m.group(2)
            if op == '.byte' and not (set(raw) <= {'cc', '90'} or ' '.join(raw) in progress.NOP_PADDING) and not in_data:
                a = int(line[3:11], 16)
                if out and out[-1][1] == a:
                    out[-1][1] = a + len(raw)
                else:
                    out.append([a, a + len(raw), sec])
            elif op not in ('.byte', '.long', '.asciz'):
                in_data = False
    return out
def is_code(a, data):
    body = data.rstrip(b'\xcc\x90')
    if body.count(0) * 4 > len(body):
        return False  # a quarter zero bytes: a table or fill (00 00 decodes as add [eax], al)
    n = odd = 0
    end = 0
    for i in cs.disasm(data, a):
        n += 1
        odd += i.mnemonic in ODD or i.bytes[:2] == b'\0\0' or i.mnemonic.startswith('f') and 'ptr [e' not in i.op_str and i.mnemonic in ('fbld', 'fbstp')
        end = i.address + i.size - a
        if i.mnemonic in ('ret', 'jmp', 'int3') and end >= len(data.rstrip(b'\xcc\x90')):
            break
    return n >= 1 and end >= len(data.rstrip(b'\xcc\x90')) and odd * 20 <= n
sec_of = {s.name: s for s in X.sections}
syms, ranges = [], []
for a, b, sec in runs():
    s = sec_of[sec]
    data = X.read(a, b - a)
    k = 0
    while (a + k) % 4 == 0 and k + 4 <= len(data):
        p = int.from_bytes(data[k:k + 4], 'little')
        if not (s.vaddr <= p < s.vaddr + s.vsize):
            break
        k += 4
    if k >= 8:
        syms.append(f'{a:08X} CodeSecTable_{a:08X}  # mechanical: table of {k // 4} pointers into {sec} (jump/pointer table no decoded code refers to)')
        ranges.append(f'{a:08X} {a + k:08X}  # {sec}: pointer table (unknown.py)')
        a, data = a + k, data[k:]
    if not data.strip(b'\xcc\x90'):
        continue
    pad = len(data) - len(data.lstrip(b'\xcc\x90'))   # alignment fill in front of the run
    a, data = a + pad, data[pad:]
    if is_code(a, data):
        syms.append(f'{a:08X} UnreachedCode_{a:08X} func  # mechanical: {len(data)} bytes of code that no decoded path reaches (no call, jump or table points here)')
    else:
        syms.append(f'{a:08X} CodeSecData_{a:08X}  # mechanical: {len(data)} bytes of data inside {sec} that no decoded code refers to')
        ranges.append(f'{a:08X} {a + len(data):08X}  # {sec}: unreferenced data (unknown.py)')
print('\n'.join(syms))
print('\n'.join(ranges), file=sys.stderr)
