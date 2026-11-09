"""Persistent Python worker: reads JSON lines {"code": str} on stdin, execs them in one namespace, answers with one
JSON line {"out": str, "err": str} on fd 3-free stdout channel (we write to the original stdout, user prints captured)."""
import contextlib, io, json, os, sys, traceback

try:
    import resource
    lim = int(os.environ.get("G4G_MEM_GB", "16")) * 2**30
    resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
except Exception:
    pass

real_out = sys.stdout
ns = {"__name__": "__repl__"}
boot = os.environ.get("G4G_REPL_BOOT")
if boot:
    exec(open(boot, encoding="utf-8").read(), ns)
real_out.write(json.dumps({"ready": True}) + "\n"); real_out.flush()
for line in sys.stdin:
    try:
        code = json.loads(line)["code"]
    except Exception:
        continue
    buf = io.StringIO()
    err = ""
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            c = compile(code, "<cell>", "eval")
            is_expr = True
        except SyntaxError:
            is_expr = False
        try:
            if is_expr:
                v = eval(c, ns)
                if v is not None:
                    print(repr(v) if not hasattr(v, "to_string") else v.to_string()[:6000])
            else:
                exec(compile(code, "<cell>", "exec"), ns)
        except BaseException as e:
            tb = traceback.extract_tb(e.__traceback__)
            src = code.splitlines()
            cell = [f"  line {f.lineno}: {src[f.lineno - 1].strip() if 0 < f.lineno <= len(src) else ''}"
                    for f in tb if f.filename == "<cell>"]
            err = "Traceback (cell):\n" + "\n".join(cell[-3:]) + f"\n{type(e).__name__}: {str(e)[:1500]}"
    real_out.write(json.dumps({"out": buf.getvalue(), "err": err}) + "\n"); real_out.flush()
