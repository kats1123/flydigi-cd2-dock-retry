"""Exercise the shipped CD2 machine code. UART, printf and USB hardware are stubbed."""
from pathlib import Path
import sys
import unicorn as uc
from unicorn import riscv_const as rv

RAM = 0x20000000
STOP = 0xBFFC
STATE, TIMER, ACK, LINK = (RAM+i for i in (0x126, 0x124, 0x120, 0x1684))
TRACE = RAM + 0x3ff0

class Dock:
    def __init__(self, image):
        self.u = uc.Uc(uc.UC_ARCH_RISCV, uc.UC_MODE_RISCV32)
        self.u.mem_map(0x5000, 0x7000)
        self.u.mem_write(0x5000, image)
        self.u.mem_map(RAM, 0x4000)
        self.u.mem_write(RAM, image[0x5d00:])
        self.u.mem_map(0x40023000, 0x1000)
        self.tx = []
        self.u.hook_add(uc.UC_HOOK_CODE, self.hook)
        self.set(2, RAM+0x3ff0)
        self.set(3, RAM+0x8c0)
        self.u.mem_write(RAM+0x21fd,b'\x01')

    def get(self, n):
        return self.u.reg_read(rv.UC_RISCV_REG_X0+n)

    def set(self, n, value):
        self.u.reg_write(rv.UC_RISCV_REG_X0+n, value)

    def pc(self, address):
        self.u.reg_write(rv.UC_RISCV_REG_PC,address)

    def read(self, address, size=1):
        return int.from_bytes(self.u.mem_read(address,size),'little')

    def hook(self, u, address, size, unused):
        if address in (0x8a10,0x8a50,0x8b4e):
            self.pc(self.get(1))
            return
        if address == 0x895e:
            u.mem_write(self.get(10),bytes(u.mem_read(self.get(11),self.get(12))))
            self.pc(self.get(1))
            return
        if address == 0x5b06:
            self.tx.append(bytes(u.mem_read(self.get(10),self.get(11))))
            self.pc(self.get(1))
            return
        # WCH XW compressed byte/halfword memory operations, using binutils
        # Xwchc immediate layouts. Unicorn otherwise assigns FP semantics.
        op = self.read(address,2)
        kind = op & 0xe003
        if kind in (0x2000,0x2002,0xa000,0xa002):
            width = 2 if kind & 2 else 1
            if width == 2:
                offset = ((op>>10)&7)*8 + ((op>>5)&3)*2
            else:
                offset = ((op>>12)&1) + ((op>>10)&3)*8 + ((op>>5)&3)*2
            base, reg = 8+((op>>7)&7), 8+((op>>2)&7)
        elif op & 0xf863 in (0x8000,0x8020,0x8040,0x8060):
            width = 2 if op & 32 else 1
            offset = (op>>7)&15 if width==1 else ((op>>8)&7)*2+((op>>7)&1)*16
            base, reg = 2, 8+((op>>2)&7)
        else:
            return
        dest = self.get(base)+offset
        store = bool(kind & 0x8000) if kind in (0x2000,0x2002,0xa000,0xa002) else bool(op&64)
        if store:
            u.mem_write(dest,(self.get(reg) % (1<<(8*width))).to_bytes(width,'little'))
        else:
            self.set(reg,self.read(dest,width))
        self.pc(address+2)

    def run(self, start, end=STOP):
        self.u.emu_start(start,end,count=10000)
        assert self.u.reg_read(rv.UC_RISCV_REG_PC)==end,hex(start)

    def call(self, start, *args):
        sp=self.get(2)
        self.set(1,STOP)
        for i, value in enumerate(args,10): self.set(i,value)
        self.run(start)
        assert self.get(2)==sp

    def tick(self, n=1):
        for _ in range(n): self.call(0x6c82)

    def send(self):
        self.call(0x6e14)
        self.tick(2)
        assert self.read(STATE)==3 and self.tx[-1][:3]==bytes.fromhex('5aa501')

    def rx(self, valid=True):
        # Feed the stock receive parser one byte at a time at its normal entry.
        packet=bytearray.fromhex('5a a5 01 04 06 01 0c')
        if not valid: packet[-1]^=1
        for byte in packet: self.call(0x5b58,byte)

def verify(image):
    d=Dock(image)
    d.set(2,0)
    d.u.mem_write(TRACE,b'\xff'*8)
    d.run(0x7e84,0x7e8c)
    assert d.get(2)==TRACE and d.read(TRACE,8)==0
    d.u.mem_write(LINK,b'\x01')
    d.send()
    payload=d.tx[0]
    for tick in range(1,514):
        d.tick()
        assert len(d.tx)==1+sum(tick>=t for t in (16,64,256)),tick
        assert d.read(LINK)==int(tick<512),tick
    assert d.tx==[payload]*4 and d.read(STATE)==1
    assert bytes(d.u.mem_read(TRACE,5))==bytes([1,3,0,1,0])
    d.tick(20)
    assert len(d.tx)==4 and d.read(STATE)==1
    d.call(0x6e14)
    d.tick()
    assert d.read(STATE)==3
    d.rx(False)
    assert d.read(ACK)==0 and d.read(TRACE+4)==1
    d.rx()
    d.tick()
    assert d.read(STATE)==4 and d.read(LINK)==1 and d.read(TRACE+2)==1
    assert d.read(TRACE+5)==14
    assert d.read(RAM+0x1630)==2
    # Run the normal periodic USB status producer and USB send queue.
    d.u.mem_write(RAM+0xfe,b'\x01')
    d.call(0x7b54)
    d.call(0x7014)
    status=bytes(d.u.mem_read(RAM+0x15f0,64))
    assert status[:4]==bytes.fromhex('5aa5ef08') and status[7]==1
    assert sum(status[2:10])%256==status[10] and status[16:20]==b'CD2\x01'
    assert status[20:27]==bytes([2,3,1,1,1,14,2])

    for delay in (0,15,16,63,64,255,256,511,512):
        d=Dock(image)
        d.send()
        d.tick(delay)
        d.rx()
        sent=len(d.tx)
        d.tick()
        assert d.read(STATE)==4 and d.read(TIMER,2)==0 and d.read(LINK)==1
        d.tick(9)
        assert len(d.tx)==sent and d.read(STATE)==1,delay

    d=Dock(image)
    d.send()
    d.call(0x6ec0)  # Queue stock unacknowledged non-status traffic.
    d.tick(512)
    assert d.tx==[d.tx[0]]*4
    d.tick(2)
    assert d.tx[-1][2]==2 and d.read(STATE)==4
    d.tick(20)
    assert len(d.tx)==5

    for cmd, length in ((0xef,11),(0xef,12),(0x14,11)):
        d=Dock(image)
        original=bytes.fromhex('5aa5')+bytes([cmd])+bytes(range(length-3))
        d.u.mem_write(RAM+0x200,original)
        d.u.mem_write(TRACE,bytes(range(1,7)))
        d.u.mem_write(RAM+0x1630,b'\x02')
        d.call(0x6fb6,RAM+0x200,length)
        report=bytes(d.u.mem_read(RAM+0x15f0,64))
        assert report[:length]==original and d.read(0x40023428,2)==64
        trailer=b'CD2\x01\x01\x02\x03\x04\x05\x06\x02' if (cmd,length)==(0xef,11) else bytes(11)
        assert report[16:27]==trailer
    print('PASS: boot counters; stock queue and parser; cached frame retries at 16/64/256; bounded timeout; empty and nonempty queues; nine reply timings; bad checksum; redocking; 64-byte HID transfer and trailer isolation.')

if __name__=='__main__':
    verify(Path(sys.argv[1]).read_bytes())
    if len(sys.argv)==4:
        for file,expected_link in ((sys.argv[2],0),(sys.argv[3],1)):
            d=Dock(Path(file).read_bytes())
            d.u.mem_write(LINK,b'\x01')
            d.send()
            for tick in range(1,5101):
                if tick%1000==0: d.call(0x6e14)
                d.tick()
                if tick==50: assert d.read(LINK)==expected_link
            assert d.read(LINK)==expected_link and len(d.tx)==6
            print(f'PASS: {Path(file).name} link={expected_link}, six original transmissions, zero replies, 5100 service ticks')
