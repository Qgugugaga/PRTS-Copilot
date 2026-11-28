"""Read import and certificate directory headers without extracting a PE member."""
def summarize_pe(stream, size):
    def read_at(offset, amount):
        if offset < 0 or amount < 0 or offset + amount > size:
            raise ValueError('PE read outside member')
        stream.seek(offset)
        return stream.read(amount)

    def integer(data, offset, length=4):
        return int.from_bytes(data[offset:offset + length], 'little')

    dos = read_at(0, 64)
    pe = integer(dos, 60)
    if dos[:2] != b'MZ' or not 64 <= pe < min(size, 2**20):
        raise ValueError('Invalid PE DOS header')
    header = read_at(pe, 24)
    if header[:4] != b'PE\0\0':
        raise ValueError('Invalid PE signature')
    machine = integer(header, 4, 2)
    count = integer(header, 6, 2)
    opt_len = integer(header, 20, 2)
    if not 1 <= count <= 96:
        raise ValueError('Unexpected PE section count')
    opt = read_at(pe + 24, opt_len)
    magic = integer(opt, 0, 2)
    if magic not in (0x10b, 0x20b):
        raise ValueError('Unsupported PE optional header')
    directories = 112 if magic == 0x20b else 96
    sections = read_at(pe + 24 + opt_len, count * 40)

    def map_rva(rva):
        for base in range(0, len(sections), 40):
            start, raw_size, raw_offset = (integer(sections, base+i) for i in (12, 16, 20))
            if start <= rva < start + raw_size:
                return raw_offset + rva - start
        raise ValueError('PE relative address is not backed by a section')

    def names(index, stride, name_offset):
        at = directories + index * 8
        if at+8 > opt_len or not (rva := integer(opt, at)):
            return []
        start = map_rva(rva)
        names_found = []
        for i in range(128):
            row = read_at(start+i*stride, stride)
            if not any(row):
                return names_found
            address = integer(row, name_offset)
            if index == 13 and integer(row, 0) & 1 == 0:
                image_base = integer(opt, 24, 8) if magic == 0x20b else integer(opt, 28)
                address -= image_base
            offset = map_rva(address)
            raw = read_at(offset, min(256, size-offset))
            if b'\0' not in raw:
                raise ValueError('Unterminated PE import name')
            names_found.append(raw.split(b'\0', 1)[0].decode('ascii'))
        raise ValueError('Import table exceeds static inspection bound')

    return {'machine': hex(machine), 'embedded_certificate_bytes': integer(opt, directories+36),
            'imports': names(1, 20, 12), 'delay_imports': names(13, 32, 4)}
