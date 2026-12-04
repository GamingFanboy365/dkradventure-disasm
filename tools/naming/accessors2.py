# accessors2.py ASMDIR BODIES.pkl (from smallbodies.py): mechanical names for the remaining unreferenced bodies <= 16 bytes.
# Precise shapes first; otherwise a category name, with the body in the comment.
import csv, re, sys, pickle, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import symeval
A = sys.argv[1]
ALL = '--all' in sys.argv  # every remaining function, any size, placeholders included
fs = {r['name']: r for r in csv.DictReader(open(A + '/functions.csv'))}
bodies = pickle.load(open(sys.argv[2], 'rb'))
named = set()
for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'config', 'symbols.txt')):
    p = l.split('#')[0].split()
    if len(p) >= 2: named.add(p[1])
O = r'(?: \+ (0x[0-9a-f]+|\d+))?'          # optional +offset
N = r'(-?0x[0-9a-f]+|-?\d+)'
G = r'(dat_[0-9A-F]{8}|g_\w+)'
def h(x):
    if x is None: return '0'
    if re.fullmatch(r'-?0x[0-9a-f]+|-?\d+', x):
        v = int(x, 16) if '0x' in x else int(x)
        v &= 0xffffffff
        if v >= 0x80000000: v -= 1 << 32
        return ('M%X' % -v) if v < 0 else '%X' % v
    return x
pats = [
    (r'ret ' + N, 'NullsubArgs{0}', 'empty, pops 0x{0} bytes of arguments'),
    (r'xor eax, eax; ret ' + N, 'ReturnZero', 'returns 0 (pops 0x{0})'),
    (r'mov al, ' + N + r'; ret(?: \S+)?', 'ReturnByte{0}', 'returns (byte) 0x{0}'),
    (r'or eax, 0xffffffff; ret', 'ReturnMinusOne', 'returns -1'),
    (r'mov eax, ' + N + '; ret ' + N, 'ReturnConst{0}', 'returns 0x{0}'),
    (r'mov eax, ' + G + '; ret', 'ReturnAddrOf_{0}', 'returns &{0}'),
    (r'mov eax, dword ptr \[esp \+ 4\]; mov edx, dword ptr \[ecx' + O + r'\]; imul eax, eax, ' + N + r'; add eax, edx; ret 4', 'GetElementPtr{0}_Stride{1}', 'returns (this+0x{0}) + arg*0x{1}'),
    (r'mov eax, dword ptr \[esp \+ 4\]; mov edx, dword ptr \[ecx' + O + r'\]; shl eax, ' + N + r'; add eax, edx; ret 4', 'GetElementPtr{0}_Shift{1}', 'returns (this+0x{0}) + (arg<<{1})'),
    (r'mov eax, dword ptr \[esp \+ 4\]; imul eax, eax, ' + N + r'; add eax, ecx; ret 4', 'GetInlineElementPtr_Stride{0}', 'returns this + arg*0x{0}'),
    (r'mov eax, dword ptr \[esp \+ 4\]; shl eax, ' + N + r'; add eax, ecx; ret 4', 'GetInlineElementPtr_Shift{0}', 'returns this + (arg<<{0})'),
    (r'mov eax, dword ptr \[esp \+ 4\]; lea eax, \[eax \+ eax\*2\]; lea eax, \[ecx \+ eax\*4' + O + r'\]; ret 4', 'GetInlineElementPtr{0}_Stride12', 'returns this+0x{0} + arg*12'),
    (r'mov eax, dword ptr \[esp \+ 4\]; mov ecx, dword ptr \[ecx' + O + r'\]; lea eax, \[eax \+ eax\*2\]; lea eax, \[ecx \+ eax\*4\]; ret 4', 'GetElementPtr{0}_Stride12', 'returns (this+0x{0}) + arg*12'),
    (r'mov eax, dword ptr \[esp \+ 4\]; lea eax, \[ecx \+ eax\*4' + O + r'\]; ret 4', 'GetInlineDwordPtr{0}', 'returns &((dword*)(this+0x{0}))[arg]'),
    (r'mov eax, dword ptr \[esp \+ 4\]; imul eax, eax, ' + N + r'; lea eax, \[eax \+ ecx' + O + r'\]; ret 4', 'GetInlineElementPtr{1}_Stride{0}', 'returns this+0x{1} + arg*0x{0}'),
    (r'mov dword ptr \[ecx' + O + r'\], ' + N + '; ret', 'SetMember{0}To{1}', 'this+0x{0} = 0x{1}'),
    (r'mov byte ptr \[ecx' + O + r'\], ' + N + '; ret', 'SetMemberByte{0}To{1}', 'byte this+0x{0} = 0x{1}'),
    (r'mov eax, ecx; mov dword ptr \[eax' + O + r'\], ' + N + '; ret', 'SetMember{0}To{1}ReturnThis', 'this+0x{0} = 0x{1}, returns this'),
    (r'mov eax, ecx; mov dword ptr \[eax\], ' + G + '; ret', 'StoreVtable_{0}', 'this+0 = &{0} (vtable), returns this'),
    (r'mov dword ptr \[ecx\], ' + G + '; ret', 'StoreVtableNoReturn_{0}', 'this+0 = &{0} (vtable)'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; and eax, ' + N + '; ret', 'GetMember{0}And{1}', 'returns (this+0x{0}) & 0x{1}'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; shr eax, ' + N + '; and eax, ' + N + '; ret', 'GetMember{0}Bits{1}_{2}', 'returns ((this+0x{0}) >> {1}) & 0x{2}'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; shl eax, ' + N + '; sar eax, ' + N + '; ret', 'GetMember{0}SignedBits{1}_{2}', 'returns ((this+0x{0}) << {1}) >> {2} (signed bit-field)'),
    (r'mov ecx, dword ptr \[ecx' + O + r'\]; mov eax, dword ptr \[esp \+ 4\]; mov dword ptr \[eax\], ecx; ret 4', 'CopyMember{0}ToArg', '*arg = this+0x{0}, returns arg'),
    (r'mov eax, dword ptr fs:\[' + N + r'\]; ret', 'ReadKpcr{0}', 'returns the dword at fs:0x{0} (KPCR)'),
    (r'movzx eax, byte ptr fs:\[' + N + r'\]; ret', 'ReadKpcrByte{0}', 'returns the byte at fs:0x{0} (KPCR)'),
    (r'mov ecx, dword ptr \[ecx' + O + r'\]; mov eax, dword ptr \[ecx\]; jmp dword ptr \[eax' + O + r'\]', 'ForwardToMember{0}Vfunc{1}', 'tail-calls vtable +0x{1} of the object at this+0x{0}'),
    (r'mov eax, dword ptr \[ecx\]; jmp dword ptr \[eax' + O + r'\]', 'ForwardToOwnVfunc{0}', 'tail-calls its own vtable +0x{0}'),
    (r'mov ecx, dword ptr \[' + G + r'\]; mov eax, dword ptr \[ecx\]; jmp dword ptr \[eax' + O + r'\]', 'ForwardToGlobalVfunc_{0}_{1}', 'tail-calls vtable +0x{1} of {0}'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; test eax, eax; je loc_\w+; mov eax, dword ptr \[eax' + O + r'\]; ret; loc_\w+:; xor eax, eax; ret', 'GetIndirectOrNull{0}_{1}', 'returns (this+0x{0})->+0x{1}, or 0 when null'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; test eax, eax; je loc_\w+; add eax, ' + N + r'; ret; loc_\w+:; xor eax, eax; ret', 'GetMember{0}AdjustedOrNull{1}', 'returns (this+0x{0}) + 0x{1} (base-class adjust), or 0 when null'),
    (r'mov eax, dword ptr \[ecx\]; mov eax, dword ptr \[eax' + O + r'\]; test eax, eax; je loc_\w+; add eax, ' + N + r'; ret; loc_\w+:; xor eax, eax; ret', 'GetIndirect0_{0}AdjustedOrNull{1}', 'returns (this->+0x{0}) + 0x{1}, or 0 when null'),
    (r'mov eax, ecx; mov ecx, dword ptr \[esp \+ 4\]; mov ecx, dword ptr \[ecx\]; mov dword ptr \[eax\], ecx; ret 4', 'CopyCtor4', 'ctor: this+0 = *arg, returns this'),
    (r'mov edx, dword ptr \[ecx' + O + r'\]; xor eax, eax; cmp edx, ' + N + '; sete al; ret', 'IsMember{0}Eq{1}', 'returns (this+0x{0}) == 0x{1}'),
    (r'mov edx, dword ptr \[ecx' + O + r'\]; xor eax, eax; test edx, edx; sete al; ret', 'IsMember{0}Zero', 'returns (this+0x{0}) == 0'),
    (r'mov edx, dword ptr \[ecx' + O + r'\]; xor eax, eax; test edx, edx; setne al; ret', 'IsMember{0}NonZero', 'returns (this+0x{0}) != 0'),
    (r'xor eax, eax; cmp dword ptr \[ecx' + O + r'\], eax; sete al; ret', 'IsMember{0}Zero', 'returns (this+0x{0}) == 0'),
    (r'xor eax, eax; cmp dword ptr \[ecx' + O + r'\], eax; setne al; ret', 'IsMember{0}NonZero', 'returns (this+0x{0}) != 0'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; test eax, eax; setne al; ret', 'IsMember{0}NonZero', 'returns (this+0x{0}) != 0'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; test eax, eax; jne loc_\w+; mov eax, dword ptr \[' + G + r'\]; loc_\w+:; ret', 'GetMember{0}Or_{1}', 'returns this+0x{0}, or {1} when 0'),
    (r'push ' + N + r'; call _unlock; pop ecx; ret', 'UnlockCrtLock{0}', '_unlock(0x{0}) (CRT __finally block)'),
    (r'mov eax, dword ptr \[esp \+ 4\]; mov dword ptr \[' + G + r'\], eax; ret', 'SetGlobal_{0}', '{0} = arg'),
    (r'push ' + N + r'; call operator_new; add esp, 4; mov dword ptr \[' + G + r'\], eax; ret', 'AllocGlobal_{1}', '{1} = operator new(0x{0})'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; sub eax, dword ptr \[ecx' + O + r'\]; ret', 'GetMember{0}Minus{1}', 'returns (this+0x{0}) - (this+0x{1})'),
    (r'mov edx, dword ptr \[ecx' + O + r'\]; mov eax, dword ptr \[ecx' + O + r'\]; sub eax, edx; ret', 'GetMember{1}Minus{0}', 'returns (this+0x{1}) - (this+0x{0})'),
    (r'fld dword ptr \[ecx' + O + r'\]; fsub dword ptr \[ecx' + O + r'\]; ret', 'GetMemberFloat{0}Minus{1}', 'returns float (this+0x{0}) - (this+0x{1})'),
    (r'fild dword ptr \[ecx' + O + r'\]; ret', 'GetMemberAsFloat{0}', 'returns (float) int this+0x{0}'),
    (r'movzx eax, byte ptr \[ecx' + O + r'\]; ret', 'GetMemberByte{0}', 'returns the byte at this+0x{0}'),
    (r'movzx eax, word ptr \[ecx' + O + r'\]; ret', 'GetMemberWord{0}', 'returns the word at this+0x{0}'),
    (r'mov eax, dword ptr \[esp \+ 4\]; mov edx, dword ptr \[esp \+ 8\]; mov dword ptr \[ecx\], eax; mov dword ptr \[ecx \+ 4\], edx; ret 8', 'SetMemberPair0', 'this+0 = arg0, this+4 = arg1'),
    (r'mov eax, ecx; xor ecx, ecx; (?:mov (?:dword|byte) ptr \[eax(?: \+ 0x[0-9a-f]+)?\], c?l?x?; )+ret(?: 4)?', 'CtorZeroFields', 'ctor: zeroes several fields, returns this'),
    (r'xor eax, eax; (?:mov (?:dword|byte) ptr \[ecx(?: \+ 0x[0-9a-f]+)?\], (?:eax|al); )+ret', 'ZeroFields', 'zeroes several fields'),
    (r'mov eax, ecx; (?:and dword ptr \[eax(?: \+ 0x[0-9a-f]+)?\], 0; )+ret', 'CtorZeroFields', 'ctor: zeroes several fields, returns this'),
    (r'mov eax, dword ptr \[esp \+ 4\]; mov eax, dword ptr \[eax' + O + r'\]; ret 4', 'GetArgMember{0}', 'returns the dword at arg+0x{0}'),
    (r'mov eax, dword ptr \[esp \+ 4\]; mov eax, dword ptr \[eax\*4 \+ ' + G + r'\]; ret', 'GetTableEntry_{0}', 'returns {0}[arg]'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; mov ecx, dword ptr \[esp \+ 4\]; mov ax, word ptr \[eax \+ ecx\*2\]; ret 4', 'GetWordElement{0}', 'returns ((word*)(this+0x{0}))[arg]'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; add eax, dword ptr \[esp \+ 4\]; ret 4', 'GetMember{0}PlusArg', 'returns (this+0x{0}) + arg'),
    (r'mov eax, dword ptr \[ecx' + O + r'\]; mov edx, dword ptr \[ecx' + O + r'\]; ret', 'GetMemberPair{0}_{1}', 'returns edx:eax = (this+0x{1}):(this+0x{0})'),
]
MATH = [(r'fld dword ptr \[esp \+ 4\]; fsqrt; ret', 'sqrtf'), (r'fld dword ptr \[esp \+ 4\]; fcos; ret', 'cosf'),
        (r'fld dword ptr \[esp \+ 4\]; fsin; ret', 'sinf'), (r'fld dword ptr \[esp \+ 4\]; fabs; ret', 'fabsf'),
        (r'fld dword ptr \[esp \+ 4\]; call _CIacos; ret', 'acosf'), (r'fld dword ptr \[esp \+ 4\]; call _CIasin; ret', 'asinf'),
        (r'fld dword ptr \[esp \+ 4\]; fld dword ptr \[esp \+ 8\]; fpatan; ret', 'atan2f'),
        (r'fld dword ptr \[esp \+ 4\]; fldlg2; fxch st\(1\); fyl2x; ret', 'log10f'),
        (r'fld dword ptr \[esp \+ 4\]; fldln2; fxch st\(1\); fyl2x; ret', 'logf'),
        (r'fld dword ptr \[esp \+ 4\]; ret 4', 'ReturnFloatArg')]
def category(s):
    if re.search(r'\bebp\b', s) and 'push ebp' not in s: return 'SehFunclet', 'SEH filter/handler block (uses the parent frame\'s ebp)'
    m = re.search(r'\b(?:call|jmp) (?!dword\b)([A-Za-z_]\w*)', s)
    if m and not m.group(1).startswith(('loc_', 'func_')): return 'Wrap_' + m.group(1), 'calls ' + m.group(1)
    if m: return 'TailFragment', 'jumps into other code'
    if re.search(r'(?:jmp|call) dword ptr \[', s): return 'VirtualForward', 'calls through a vtable/function pointer'
    if re.search(r'ptr \[[^\]]+\], |\b(?:and|or|inc|dec|add|sub|neg|not) (?:dword|byte|word) ptr \[', s):
        return ('InitFields' if s.startswith('mov eax, ecx') else 'SetFields'), 'writes fields'
    if re.search(r'\bf(?:ld|ild)\b', s) and not re.search(r'fstp|fistp', s): return 'GetFloatExpr', 'computes a float from its fields/args'
    if re.search(r'\bset\w+ al|sbb eax, eax|mov al, ', s): return 'TestExpr', 'computes a boolean from its fields/args'
    return 'GetExpr', 'computes a value from its fields/args'
out = []; cats = 0
for k, v in sorted(bodies.items()):
    if v is None: continue
    placeholder = not k.startswith('func_')
    if placeholder and not ALL: continue
    f = fs.get(k)
    if not f or (not ALL and (int(f['size']) > 16 or f['xrefs'] != '0')): continue
    s = '; '.join(v); addr = f['address']
    name = None
    for p, n in MATH:
        if re.fullmatch(p, s): name, c = n + '_' + addr, 'float wrapper: ' + n + ' of the stack argument'
    if not name:
        for p, n, c in pats:
            m = re.fullmatch(p, s)
            if m:
                g = [h(x) for x in m.groups()]
                name, c = n.format(*g) + '_' + addr, c.format(*g); break
    if not name:
        e = symeval.describe(v)
        if e: name, c = 'Expr_' + e + '_' + addr, 'body: ' + s[:140]
    if not name:
        n, c = category(s); name = n + '_' + addr; c = c + ': ' + s[:120]; cats += 1
    name = re.sub(r'\W', '_', name)
    if placeholder:   # keep the class the RTTI / this-call analysis found
        name = k.rsplit('__', 1)[0] + '__' + name
        c = c + ' (class from ' + ('RTTI' if '__vfunc_' in k else 'this-calls') + ')'
    if name in named: continue
    out.append(f'{addr} {name} func  # mechanical: {c}')
print('\n'.join(out)); print(len(out), 'category-only', cats, file=sys.stderr)
