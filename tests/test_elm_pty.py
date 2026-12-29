"""OS pseudo-terminal integration, independent of the in-process SimTransport.

No physical port enumeration, device paths, vehicle access or external code.
"""
import os
import select
import threading
import time
import unittest
from jodiag.elm_probe import query

@unittest.skipUnless(os.name=="posix" and hasattr(os,"openpty"),"POSIX pseudo-terminal required")
class PtyTests(unittest.TestCase):
    def exchange(self,parts,*,disconnect=False):
        import termios
        import tty
        master,slave=os.openpty()
        tty.setraw(slave)
        commands=[];errors=[]
        master_closed=threading.Event()
        class Transport:
            def reset_input_buffer(self):
                termios.tcflush(slave,termios.TCIFLUSH)
            def write(self,data):
                return os.write(slave,data)
            def read(self,n):
                if not select.select([slave],[],[],.02)[0]:return b""
                data=os.read(slave,n)
                if not data:raise OSError("Virtual link closed")
                return data
        def peer():
            try:
                pending=b""
                deadline=time.monotonic()+2
                while b"\r" not in pending and time.monotonic()<deadline:
                    if select.select([master],[],[],.05)[0]:
                        pending+=os.read(master,64)
                commands.append(pending)
                if pending!=b"ATI\r":raise AssertionError("Unexpected local command")
                for piece in parts:
                    os.write(master,piece)
                    time.sleep(.005)
                if disconnect:
                    os.close(master);master_closed.set()
            except (OSError,AssertionError) as exc:errors.append(str(exc))
        th=threading.Thread(target=peer,daemon=True);th.start()
        try:
            if disconnect:
                with self.assertRaises((OSError,TimeoutError)):
                    query(Transport(),"ATI",timeout=.4)
            elif not any(b">" in x for x in parts):
                with self.assertRaises(TimeoutError):query(Transport(),"ATI",timeout=.2)
            else:
                self.assertEqual(query(Transport(),"ATI",timeout=1),"ELM327 v2.3")
        finally:
            th.join(3)
            os.close(slave)
            if not master_closed.is_set():os.close(master)
        self.assertFalse(th.is_alive())
        self.assertEqual(errors,[])
        self.assertEqual(commands,[b"ATI\r"])

    def test_fragmented_prompt(self):
        self.exchange([b"AT",b"I\rELM",b"327 v",b"2.3\r",b">"])

    def test_missing_prompt(self):
        self.exchange([b"ATI\rELM327 v2.3\r"])

    def test_link_closed(self):
        self.exchange([b"ATI\rELM"],disconnect=True)
