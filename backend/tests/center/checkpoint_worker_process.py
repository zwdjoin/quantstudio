"""Spawn competing synthetic workers outside the test discovery entrypoint."""
import multiprocessing
import sys
from test_provider_checkpoints import competing_worker


def main():
    ctx=multiprocessing.get_context('spawn')
    gate=ctx.Barrier(2)
    workers=[ctx.Process(target=competing_worker,args=(sys.argv[1],gate)) for _ in range(2)]
    for process in workers:process.start()
    for process in workers:
        process.join(30)
        if process.is_alive():process.terminate();process.join();raise SystemExit('WORKER_TIMEOUT')
        if process.exitcode:raise SystemExit('WORKER_FAILED')


if __name__=='__main__':main()
