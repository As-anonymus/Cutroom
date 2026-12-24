import os, subprocess, sys, time
from app import config

def test_model_process_exits_with_its_worker():
    """Kill the parent outright, as a crash would, and the helper must go too."""
    helper = f"import sys,time; sys.path.insert(0,{str(config.ROOT / 'ml')!r}); import common; common.follow_parent(); time.sleep(30)"
    boss = subprocess.Popen([sys.executable, "-c", f"import subprocess,sys,os,time; e={{**os.environ,'CUTROOM_PARENT':str(os.getpid())}}; p=subprocess.Popen([sys.executable,'-c',{helper!r}],env=e); print(p.pid,flush=True); time.sleep(30)"], stdout=subprocess.PIPE, text=True)
    pid = int(boss.stdout.readline()); time.sleep(.5); os.kill(pid, 0); boss.kill(); boss.wait()
    for _ in range(50):
        try: os.kill(pid, 0)
        except ProcessLookupError: return
        time.sleep(.1)
    os.kill(pid, 9); raise AssertionError("helper outlived its worker")
