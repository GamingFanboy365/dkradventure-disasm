# symbolic evaluation of short straight-line x86 bodies -> descriptive name tokens
import re
REG32 = {'eax':'eax','ecx':'ecx','edx':'edx','al':'eax','ax':'eax','cl':'ecx','cx':'ecx','dl':'edx','dx':'edx'}
class Fail(Exception): pass
def num(x):
    v = int(x, 16) if x.startswith('0x') or x.startswith('-0x') else int(x)
    return v
def hx(v):
    if isinstance(v, int):
        if v >= 0x80000000: v -= 1 << 32
        return ('Neg%X' % -v) if v < 0 else '%X' % v
    return v
def tok(e):
    """render an expression tree to a CamelCase token"""
    if isinstance(e, int): return hx(e)
    k = e[0]
    if k == 'this': return 'This'
    if k == 'reg': return {'eax0': 'InEax', 'edx0': 'InEdx'}[e[1]]
    if k == 'arg': return 'Arg%d' % e[1]
    if k == 'glob': return e[1]
    if k == 'addrof': return 'AddrOf' + e[1]
    if k == 'mem':
        base, off, w = e[1], e[2], e[3]
        pre = {'byte':'Byte','word':'Word','dword':'','float':'Float'}.get(w, '')
        if base == ('this',): return pre + 'M' + hx(off)
        if isinstance(base, tuple) and base[0] == 'mem' and base[1] == ('this',): return pre + 'M' + hx(base[2]) + '_' + hx(off)
        return pre + 'At' + tok(base) + ('_' + hx(off) if off else '')
    if k == 'bin':
        op, a, b = e[1], e[2], e[3]
        return '%s%s%s' % (tok(a), op, tok(b))
    if k == 'un': return e[1] + tok(e[2])
    raise Fail
def simp(e):
    if isinstance(e, tuple) and e[0] == 'bin':
        op, a, b = e[1], simp(e[2]), simp(e[3])
        if isinstance(a, int) and isinstance(b, int):
            r = {'Plus': a + b, 'Minus': a - b, 'Times': a * b, 'And': a & b, 'Or': a | b, 'Xor': a ^ b}.get(op)
            if r is not None: return r & 0xffffffff
        if op == 'Plus' and b == 0: return a
        if op == 'Plus' and isinstance(b, int) and b >= 0x80000000: return ('bin', 'Minus', a, (1 << 32) - b)
        if op == 'Xor' and a == b: return 0
        return ('bin', op, a, b)
    return e
def addr(s, R, espoff):
    """parse [base + idx*scale + disp] into an expression"""
    s = s.strip()
    m = re.fullmatch(r'(\w+)', s)
    if m and re.fullmatch(r'(dat|g)_\w+', s): return ('glob', s)
    parts = re.findall(r'([+-]?)\s*([^+-]+)', s)
    acc = None
    for sign, p in parts:
        p = p.strip()
        if p in R: v = R[p]
        elif p == 'esp': v = ('esp',)
        elif '*' in p:
            r, sc = p.split('*'); v = ('bin', 'Times', R[r.strip()], int(sc))
        elif re.fullmatch(r'0x[0-9a-f]+|\d+', p): v = num(p)
        elif re.fullmatch(r'(dat|g)_\w+', p): v = ('addrof', p)
        else: raise Fail
        if sign == '-': v = ('un', 'Neg', v) if not isinstance(v, int) else (-v) & 0xffffffff
        acc = v if acc is None else ('bin', 'Plus', acc, v)
    return simp(acc)
def memref(a, w, espoff):
    """turn an address expression into a memory value"""
    # esp-relative: arguments
    if a == ('esp',) or (isinstance(a, tuple) and a[0] == 'bin' and a[2] == ('esp',)):
        off = 0 if a == ('esp',) else a[3]
        off -= espoff
        if not isinstance(off, int) or off < 4 or off % 4: raise Fail
        return ('arg', off // 4 - 1)
    if isinstance(a, tuple) and a[0] == 'glob': return ('mem', a, 0, w) if False else ('glob', a[1]) if w == 'dword' else ('mem', a, 0, w)
    if isinstance(a, tuple) and a[0] == 'bin' and a[1] == 'Plus' and isinstance(a[3], int): return ('mem', a[2], a[3], w)
    return ('mem', a, 0, w)
def evaluate(body):
    R = {'eax': ('reg', 'eax0'), 'ecx': ('this',), 'edx': ('reg', 'edx0')}
    stores = []; ret = None; flags = None; carry = None; fpu = []; espoff = 0; tail = None
    for ins in body:
        if ins.endswith(':'): raise Fail
        m = re.fullmatch(r'(\w+)(?: (.*))?', ins)
        op, ops = m.group(1), m.group(2) or ''
        args = [x.strip() for x in re.split(r',(?![^\[]*\])', ops)] if ops else []
        def val(x):
            mm = re.fullmatch(r'(byte|word|dword|qword) ptr (?:fs:)?\[(.*)\]', x)
            if mm:
                if 'fs:' in x: return ('glob', 'Kpcr' + hx(num(mm.group(2))))
                return memref(addr(mm.group(2), R, espoff), mm.group(1), espoff)
            if x in REG32: return R[REG32[x]]
            if re.fullmatch(r'-?(0x[0-9a-f]+|\d+)', x): return num(x) & 0xffffffff
            if re.fullmatch(r'(dat|g)_\w+', x): return ('addrof', x)
            raise Fail
        def setv(x, v):
            mm = re.fullmatch(r'(byte|word|dword) ptr \[(.*)\]', x)
            if mm:
                a = addr(mm.group(2), R, espoff)
                d = memref(a, mm.group(1), espoff)
                stores.append((d, simp(v))); return
            if x in REG32: R[REG32[x]] = simp(v); return
            raise Fail
        B = {'add':'Plus','sub':'Minus','and':'And','or':'Or','xor':'Xor','imul':'Times','shl':'Shl','shr':'Shr','sar':'Sar'}
        if op in ('mov', 'movzx', 'movsx'): setv(args[0], val(args[1]))
        elif op == 'lea': setv(args[0], addr(re.fullmatch(r'\[(.*)\]', args[1]).group(1), R, espoff))
        elif op in B and len(args) == 2:
            if op == 'and' and args[1] in ('0',): setv(args[0], 0); continue
            if op == 'or' and args[1] in ('0xffffffff', '-1'): setv(args[0], 0xffffffff); continue
            a0, a1 = val(args[0]), val(args[1])
            if op == 'sub': carry = ('bin', 'Below', a0, a1)
            setv(args[0], ('bin', B[op], a0, a1)); flags = ('test', val(args[0]))
        elif op == 'imul' and len(args) == 3: setv(args[0], ('bin', 'Times', val(args[1]), val(args[2])))
        elif op in ('inc', 'dec'):
            v0 = val(args[0])
            if op == 'inc' and isinstance(v0, tuple) and v0[0] == 'un' and v0[1] == 'MinusBool': setv(args[0], ('un', 'Not', v0[2]))
            else: setv(args[0], ('bin', 'Plus' if op == 'inc' else 'Minus', v0, 1))
        elif op == 'neg':
            v0 = val(args[0]); carry = ('bin', 'Ne', v0, 0)
            setv(args[0], v0[2] if isinstance(v0, tuple) and v0[0] == 'un' and v0[1] == 'MinusBool' else ('un', 'Neg', v0))
        elif op == 'not': setv(args[0], ('un', 'Not', val(args[0])))
        elif op == 'bswap': setv(args[0], ('un', 'ByteSwap', val(args[0])))
        elif op == 'cmp': flags = ('cmp', val(args[0]), val(args[1])); carry = ('bin', 'Below', val(args[0]), val(args[1]))
        elif op == 'sbb' and args[0] == args[1] and args[0] in REG32 and carry is not None:
            setv(args[0], ('un', 'MinusBool', carry))
        elif op == 'test': flags = ('cmp', val(args[0]), 0) if args[0] == args[1] else ('cmp', ('bin', 'And', val(args[0]), val(args[1])), 0)
        elif op.startswith('set') and flags:
            cc = {'sete':'Eq','setne':'Ne','setl':'Lt','setg':'Gt','setle':'Le','setge':'Ge','setb':'Below','seta':'Above','setbe':'BelowEq','setae':'AboveEq'}.get(op)
            if not cc or flags[0] != 'cmp': raise Fail
            setv(args[0], ('bin', cc, flags[1], flags[2]))
        elif op in ('fld', 'fild'):
            v = val(args[0])
            if isinstance(v, tuple) and v[0] == 'mem' and op == 'fld': v = ('mem', v[1], v[2], 'float')
            elif isinstance(v, tuple) and v[0] == 'arg' and op == 'fld': v = ('arg', v[1])
            fpu.append(v if op == 'fld' else ('un', 'IntToFloat', v))
        elif op in ('fadd', 'fsub', 'fmul', 'fdiv') and len(args) == 1:
            v = val(args[0]); v = ('mem', v[1], v[2], 'float') if v[0] == 'mem' else v
            fpu[-1] = ('bin', {'fadd':'Plus','fsub':'Minus','fmul':'Times','fdiv':'Over'}[op], fpu[-1], v)
        elif op == 'fstp' and fpu:
            v = fpu.pop(); mm = re.fullmatch(r'dword ptr \[(.*)\]', args[0])
            if not mm: raise Fail
            d = memref(addr(mm.group(1), R, espoff), 'float', espoff)
            if d[0] == 'mem': d = ('mem', d[1], d[2], 'float')
            stores.append((d, simp(v)))
        elif op == 'rdtsc': R['eax'] = ('glob', 'TimeStampCounter')
        elif op == 'ret':
            ret = ('float', fpu[-1]) if fpu else ('int', R['eax'])
            break
        elif op == 'jmp' and re.fullmatch(r'dword ptr \[.*\]', ops):
            tail = ('vcall', val(args[0])); break
        else: raise Fail
    return stores, ret, tail, R
def describe(body):
    """return (name, comment) or None"""
    try:
        return _describe(body)
    except (Fail, KeyError, AttributeError, IndexError, TypeError, ValueError):
        return None
def _describe(body):
    stores, ret, tail, R = evaluate(body)
    if tail: return None
    parts = []
    for d, v in stores:
        parts.append('Set%sTo%s' % (tok(d), tok(v)))
    rv = ret[1] if ret else None
    rtok = None
    if ret and not (isinstance(rv, tuple) and rv[0] == 'reg' and stores):
        rtok = tok(rv)
    if not parts and rtok is None: return None
    if parts:
        keep = rtok == 'This' or isinstance(rv, int)
        name = '_'.join(parts) + (('_Return' + rtok) if keep and rtok else '')
    else:
        name = ('GetFloat' if ret[0] == 'float' and not rtok.startswith('Float') else 'Get') + rtok
    name = name.replace('M0_', 'M0_')
    if len(name) > 72: return None
    return name
