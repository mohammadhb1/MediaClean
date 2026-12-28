"""Regenerate the compiled QR artwork offline. Only needed when an address changes.
Development tools: segno, zxing-cpp, Pillow, base58, bech32, eth-utils, pycryptodome.
"""
import io
from pathlib import Path
import base58
import bech32
import eth_utils
from PIL import Image
import segno
import zxingcpp

SOL = 'FxiXJw4KHszS5ccyrKP96yrP1WNu8FwmQj6KvvGY9tBQ'
EVM = '0x693a856471178beb723facb1CAfbcE2867c71b66'
BTC = 'bc1ppp7vdmzq3jdnsspaejg70sevljcael5tcnw7efk0gx2ncany42zsxcc7ht'


def validate():
    assert len(base58.b58decode(SOL)) == 32
    assert eth_utils.is_checksum_address(EVM), eth_utils.to_checksum_address(EVM)
    data = [bech32.CHARSET.index(ch) for ch in BTC[3:]]
    assert BTC.startswith('bc1p') and data[0] == 1
    assert bech32.bech32_polymod(bech32.bech32_hrp_expand('bc') + data) == 0x2bc830a3
    assert len(bech32.convertbits(data[1:-6], 5, 8, False)) == 32


def code(address):
    qr = segno.make_qr(address, error='m', boost_error=False)
    stream = io.BytesIO()
    qr.save(stream, kind="png", scale=6, border=4)
    stream.seek(0)
    assert zxingcpp.read_barcode(Image.open(stream)).text == address
    n = len(qr.matrix)
    assert n <= 45
    print("Verified address format and QR", address[:5], n)
    rows = [f"0x{sum(bit << x for x, bit in enumerate(row)):x}ULL" for row in qr.matrix]
    return '    {L"%s", %d, {\n        %s}},\n' % (address, n, ',\n        '.join(
        ', '.join(rows[i:i+5]) for i in range(0, n, 5)))


if __name__ == '__main__':
    validate()
    out = Path(__file__).resolve().parents[1] / 'src' / 'wallets.hpp'
    out.write_text(
        '// Generated offline by tools/make_qr.py\n'
        'struct Wallet { const wchar_t *address; int modules; uint64_t rows[45]; };\n'
        'static constexpr Wallet wallets[] = {\n' +
        ''.join(code(address) for address in (SOL, EVM, BTC)) + '};\n', encoding='utf-8')

