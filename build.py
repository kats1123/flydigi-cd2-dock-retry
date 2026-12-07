"""Build a CD2 dock candidate from a pinned stock image. Does not access USB."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile

BASE = 0x5000
STOCK = "318051d230c8fb2b02367de2b82e340824d0bdf5618388ed5c27f5d9462b4534"
# Exclusive ends of the replaceable instruction regions.
REGIONS = {
    0x5B5C: 0x5B60, 0x5C38: 0x5C3C, 0x6CE8: 0x6CEC, 0x6D26: 0x6D3A,
    0x6D3A: 0x6D96, 0x6E6E: 0x6EBC, 0x6FEC: 0x6FF0,
    0x70CC: 0x70F2, 0x7D00: 0x7D28, 0x7D74: 0x7D88, 0x7D8A: 0x7DBC,
    0x7E88: 0x7E8C,
}
STOCK_SYMBOLS = {
    "uart_send": 0x5B06, "rx_valid": 0x5C3C, "rx_cleanup": 0x5C60,
    "task_return": 0x6CA2, "set_link": 0x6BEE, "periodic_return": 0x6EBC,
    "dma_after_length": 0x6FF0, "host_packet_ready": 0x70F2,
    "read_chip_id": 0x7D88, "boot_continue": 0x7DBC, "boot_after_sp": 0x7E8C,
    "saved_settings_return": 0x7D28,
    "rx_parser_continue": 0x5B60,
}

def build(stock_path, output, zig, linker):
    data = bytearray(stock_path.read_bytes())
    if hashlib.sha256(data).hexdigest() != STOCK:
        raise ValueError("This build requires the exact stock CD2 0.0.3.9 image.")
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        source = Path(__file__).with_name("cd2.S").resolve()
        sections = [f".p{n:x} 0x{n:x} : {{ *(.p{n:x}) }}" for n in REGIONS]
        symbols = [f"{name} = 0x{addr:x};" for name, addr in STOCK_SYMBOLS.items()]
        (directory / "link.ld").write_text("SECTIONS {\n" + "\n".join(sections + symbols) + "\n}")
        subprocess.run([zig, "cc", "-target", "riscv32-freestanding", "-mcpu=generic_rv32+m+a+c",
                        "-mabi=ilp32", "-mno-relax", "-c", str(source), "-o", "p.o"],
                       cwd=directory, check=True)
        subprocess.run([linker, "-m", "elf32lriscv", "--no-relax", "-T", "link.ld",
                        "-e", "0x5000", "p.o", "-o", "p.elf"], cwd=directory, check=True)
        with (directory / "p.elf").open("rb") as f:
            elf = ELFFile(f)
            for begin, end in REGIONS.items():
                section = elf.get_section_by_name(f".p{begin:x}")
                code = section.data()
                if section["sh_addr"] != begin or begin + len(code) > end:
                    raise ValueError(f"Code at 0x{begin:x} is {len(code)} bytes, limit {end-begin}")
                data[begin-BASE:begin-BASE+len(code)] = code
    output.write_bytes(data)
    print(len(data), hashlib.sha256(data).hexdigest(), output)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--zig", default="zig")
    parser.add_argument("--linker", default="ld.lld")
    args = parser.parse_args()
    build(args.stock, args.output, args.zig, args.linker)
