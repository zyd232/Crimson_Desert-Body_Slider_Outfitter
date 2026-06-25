"""
ZIP compression utilities with zstd (Method 93) support.

Implements ZIP 64-compatible archive creation and reading with:
- zstd compression (Method 93) - default, fast and high ratio
- DEFLATE compression (Method 8) - fallback for compatibility
- STORED (Method 0) - for already-compressed files

Public:
    - ZipConfig
    - create_zip
    - ZipReader  (context manager for reading ZIP archives with zstd support)
"""

import io
import os
import struct
import time
import zlib
import zipfile
from typing import Callable, Iterable, List, Optional, Tuple

import zstandard as zstd


class ZipConfig:
    """
    Configuration for ZIP creation.

    Parameters:
        compression: "zstd" | "deflate" | "stored"
        compression_level: compression level (1-22 for zstd, 1-9 for deflate)
        max_workers: kept for backward compatibility
        min_file_size: kept for backward compatibility
    """

    def __init__(
        self,
        compression: str = "zstd",
        compression_level: int = 3,
        max_workers: int = 0,
        min_file_size: int = 256 * 1024,
    ):
        self.compression = compression.lower()
        self.compression_level = max(1, compression_level)
        self.max_workers = max_workers
        self.min_file_size = max(0, min_file_size)


def _default_compress_policy(arcname: str) -> Tuple[int, int]:
    """
    Default compression policy for common file types.

    Returns (compress_type, compresslevel):
        - .dds, .bin: STORED (no compression)
        - .pac: zstd level 3
        - text-like: zstd level 3
        - others: zstd level 3
    """
    low = (arcname or "").lower()

    if low.endswith((".dds", ".bin")):
        return zipfile.ZIP_STORED, 0

    return 93, 3  # Method 93 = zstd


def _dos_timestamp(
    mtime: Optional[float] = None,
    atime: Optional[float] = None,
    ctime: Optional[float] = None,
) -> Tuple[int, int]:
    """
    Convert Unix timestamp to DOS date/time.
    
    DOS date (16-bit): bits 0-4=day, 5-8=month, 9-15=year-1980
    DOS time (16-bit): bits 0-4=sec/2, 5-10=min, 11-15=hour
    """
    if mtime is None:
        mtime = time.time()
    
    t = time.gmtime(mtime)
    dos_date = (((t.tm_year - 1980) & 127) << 9) | ((t.tm_mon & 15) << 4) | (t.tm_mday & 31)
    dos_time = ((t.tm_hour & 31) << 11) | ((t.tm_min & 63) << 5) | ((t.tm_sec // 2) & 31)
    return dos_date, dos_time


def _get_file_info(filepath: str) -> Tuple[int, float, float]:
    """Get file size and timestamps."""
    stat = os.stat(filepath)
    size = stat.st_size
    mtime = stat.st_mtime
    return size, mtime


class _ZipWriter:
    """
    Low-level ZIP writer supporting Method 93 (zstd).
    
    Writes ZIP archive manually because Python's zipfile module
    does not support Method 93.
    """

    # ZIP constants
    SIG_LOCAL = 0x04034b50
    SIG_CENTRAL = 0x02014b50
    SIG_END = 0x06054b50
    
    # Compression methods
    STORED = 0
    DEFLATED = 8
    ZSTD = 93

    def __init__(self, output_path: str, compression: str = "zstd", level: int = 3):
        self.output_path = output_path
        self.compression = compression.lower()
        self.level = level
        self._file = None
        self._central_dir = io.BytesIO()
        self._entries = 0
        self._total_uncompressed = 0
        self._total_compressed = 0
        
        # zstd compressor
        self._cctx = zstd.ZstdCompressor(level=level)

    def __enter__(self):
        self._file = open(self.output_path, "wb")
        return self

    def __exit__(self, *args):
        self._close()
        if self._file:
            self._file.close()

    def _close(self):
        """Write central directory and end record."""
        if self._file is None:
            return

        central_offset = self._file.tell()
        central_data = self._central_dir.getvalue()
        self._file.write(central_data)
        
        # End of Central Directory
        end_offset = self._file.tell()
        central_size = len(central_data)
        
        # Check if ZIP64 is needed
        if self._entries >= 0xFFFF or end_offset >= 0xFFFFFFFF or central_offset >= 0xFFFFFFFF:
            self._write_end_zip64(central_offset, central_size, end_offset)
        
        # Standard End of Central Directory
        self._file.write(struct.pack("<I", self.SIG_END))
        self._file.write(struct.pack("<HH", 0, 0))  # disk numbers
        self._file.write(struct.pack("<HH", 
            min(self._entries, 0xFFFF), 
            min(self._entries, 0xFFFF)
        ))
        self._file.write(struct.pack("<I", min(central_size, 0xFFFFFFFF)))
        self._file.write(struct.pack("<I", min(central_offset, 0xFFFFFFFF)))
        self._file.write(struct.pack("<H", 0))  # comment length
        # No comment

    def _write_end_zip64(self, central_offset: int, central_size: int, end_offset: int):
        """Write ZIP64 End of Central Directory records."""
        # ZIP64 End of Central Directory
        self._file.write(struct.pack("<I", 0x07064b50))  # sig
        self._file.write(struct.pack("<Q", 44))  # size of this record (fixed)
        self._file.write(struct.pack("<HH", 45, 39))  # version made by, version needed
        self._file.write(struct.pack("<HH", 0, 0))  # disk numbers
        self._file.write(struct.pack("<Q", self._entries))  # entries on disk
        self._file.write(struct.pack("<Q", self._entries))  # total entries
        self._file.write(struct.pack("<Q", central_size))  # central dir size
        self._file.write(struct.pack("<Q", central_offset))  # central dir offset
        self._file.write(struct.pack("<I", 0))  # extensible data sector (none)
        
        # ZIP64 End of Central Directory Locator
        self._file.write(struct.pack("<I", 0x06064b50))  # sig
        self._file.write(struct.pack("<I", 0))  # disk with zip64 eocd
        self._file.write(struct.pack("<Q", self._file.tell()))  # offset of zip64 eocd
        self._file.write(struct.pack("<I", 1))  # total disks

    def write_file(
        self,
        src_path: str,
        arcname: str,
        compress_type: Optional[int] = None,
        compress_level: Optional[int] = None,
    ):
        """
        Write a file to the ZIP archive.
        
        Args:
            src_path: path to source file on disk
            arcname: name inside the archive
            compress_type: override compression method (0=STORED, 8=DEFLATE, 93=ZSTD)
            compress_level: override compression level
        """
        if compress_type is None:
            if self.compression == "stored":
                compress_type = self.STORED
            elif self.compression == "deflate":
                compress_type = self.DEFLATED
            else:
                compress_type = self.ZSTD
        
        if compress_level is None:
            compress_level = self.level

        file_size, mtime = _get_file_info(src_path)
        dos_date, dos_time = _dos_timestamp(mtime)
        
        # Encode arcname
        arcname_bytes = arcname.encode("utf-8")
        utf_flag = 0x0800  # UTF-8 flag
        
        # Read file data
        with open(src_path, "rb") as f:
            data = f.read()
        
        uncompressed_size = len(data)
        self._total_uncompressed += uncompressed_size
        
        # Compress
        if compress_type == self.STORED:
            compressed_data = data
            crc32 = self._crc32(data)
        elif compress_type == self.DEFLATED:
            import zlib
            actual_level = min(compress_level, 9) if compress_level > 0 else 1
            # Use compressobj to produce raw deflate stream (no zlib header/trailer)
            cobj = zlib.compressobj(actual_level, zlib.DEFLATED, -15)
            compressed_data = cobj.compress(data) + cobj.flush()
            crc32 = self._crc32(data)
        else:  # ZSTD
            actual_level = max(1, min(compress_level, 22))
            compressed_data = self._cctx.compress(data)
            crc32 = self._crc32(data)
        
        compressed_size = len(compressed_data)
        self._total_compressed += compressed_size
        
        # Determine version made by / needed
        if compress_type == self.ZSTD:
            version_made_by = 63  # 6.3 for zstd (Windows)
            version_needed = 63
        elif compress_type == self.DEFLATED:
            version_made_by = 20
            version_needed = 20
        else:
            version_made_by = 20
            version_needed = 20
        
        local_offset = self._file.tell()

        # ── ZIP64 support ──
        # When file size or file offset exceeds uint32 range, we must use
        # ZIP64 extra fields (tag 0x0001) in both local file header and
        # central directory entry.
        # ZIP64 extra field values MUST appear in fixed order:
        #   1. original size (uncompressed)
        #   2. compressed size
        #   3. disk start number (always 0 for us, not needed)
        #   4. relative offset of local header
        need_zip64 = (
            uncompressed_size >= 0xFFFFFFFF
            or compressed_size >= 0xFFFFFFFF
            or local_offset >= 0xFFFFFFFF
        )
        if need_zip64:
            version_needed = max(version_needed, 45)  # ZIP64 requires 4.5

        # Build ZIP64 extra field data (tag 0x0001)
        # Values must appear in strict order; only include those that overflow.
        zip64_extra = bytearray()
        _has_uncomp = uncompressed_size >= 0xFFFFFFFF
        _has_comp = compressed_size >= 0xFFFFFFFF
        _has_offset = local_offset >= 0xFFFFFFFF
        if _has_uncomp:
            zip64_extra.extend(struct.pack("<Q", uncompressed_size))
        if _has_comp:
            zip64_extra.extend(struct.pack("<Q", compressed_size))
        # disk start number is always 0; skip unless it overflows (impossible)
        if _has_offset:
            zip64_extra.extend(struct.pack("<Q", local_offset))
        zip64_extra_header = struct.pack("<HH", 0x0001, len(zip64_extra))

        # Local File Header
        self._file.write(struct.pack("<I", self.SIG_LOCAL))
        self._file.write(struct.pack("<H", version_needed))  # version needed
        self._file.write(struct.pack("<H", utf_flag))  # flags
        self._file.write(struct.pack("<H", compress_type))  # compression
        self._file.write(struct.pack("<H", dos_time))  # last mod time
        self._file.write(struct.pack("<H", dos_date))  # last mod date
        self._file.write(struct.pack("<I", crc32))  # crc-32

        # Write size fields (use 0xFFFFFFFF sentinel when ZIP64 needed)
        if uncompressed_size >= 0xFFFFFFFF:
            self._file.write(struct.pack("<I", 0xFFFFFFFF))
        else:
            self._file.write(struct.pack("<I", uncompressed_size))

        if compressed_size >= 0xFFFFFFFF:
            self._file.write(struct.pack("<I", 0xFFFFFFFF))
        else:
            self._file.write(struct.pack("<I", compressed_size))

        self._file.write(struct.pack("<H", len(arcname_bytes)))  # filename length
        self._file.write(struct.pack("<H", len(zip64_extra_header) + len(zip64_extra)))  # extra field length
        self._file.write(arcname_bytes)  # filename
        # Write ZIP64 extra field (only when needed)
        if zip64_extra:
            self._file.write(zip64_extra_header)
            self._file.write(zip64_extra)

        # Write compressed data
        self._file.write(compressed_data)

        # Central Directory Entry
        attr = 0x20  # Archive attribute (Unix) | readable
        external_attr = 0x20 << 16

        self._central_dir.write(struct.pack("<I", self.SIG_CENTRAL))
        self._central_dir.write(struct.pack("<H", 45))  # version made by
        self._central_dir.write(struct.pack("<H", version_needed))  # version needed
        self._central_dir.write(struct.pack("<H", utf_flag))  # flags
        self._central_dir.write(struct.pack("<H", compress_type))  # compression
        self._central_dir.write(struct.pack("<H", dos_time))
        self._central_dir.write(struct.pack("<H", dos_date))
        self._central_dir.write(struct.pack("<I", crc32))

        # Central directory size fields (use 0xFFFFFFFF sentinel when ZIP64 needed)
        if compressed_size >= 0xFFFFFFFF:
            self._central_dir.write(struct.pack("<I", 0xFFFFFFFF))
        else:
            self._central_dir.write(struct.pack("<I", compressed_size))

        if uncompressed_size >= 0xFFFFFFFF:
            self._central_dir.write(struct.pack("<I", 0xFFFFFFFF))
        else:
            self._central_dir.write(struct.pack("<I", uncompressed_size))

        self._central_dir.write(struct.pack("<H", len(arcname_bytes)))
        self._central_dir.write(struct.pack("<H", len(zip64_extra_header) + len(zip64_extra)))  # extra field
        self._central_dir.write(struct.pack("<H", 0))  # file comment
        self._central_dir.write(struct.pack("<H", 0))  # disk number start
        self._central_dir.write(struct.pack("<H", 0))  # internal file attributes
        self._central_dir.write(struct.pack("<I", attr))  # external file attributes

        # Central directory local header offset (use 0xFFFFFFFF sentinel when ZIP64 needed)
        if local_offset >= 0xFFFFFFFF:
            self._central_dir.write(struct.pack("<I", 0xFFFFFFFF))
        else:
            self._central_dir.write(struct.pack("<I", local_offset))

        self._central_dir.write(arcname_bytes)
        # Write ZIP64 extra field in central directory (only when needed)
        if zip64_extra:
            self._central_dir.write(zip64_extra_header)
            self._central_dir.write(zip64_extra)

        self._entries += 1

    @staticmethod
    def _crc32(data: bytes) -> int:
        """Calculate CRC32."""
        import zlib
        return zlib.crc32(data) & 0xFFFFFFFF


def create_zip(
    output_zip: str,
    file_entries: Iterable[Tuple[str, str]],
    compress_policy: Optional[Callable[[str], Tuple[int, int]]] = None,
    config: Optional[ZipConfig] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> None:
    """
    Create a ZIP archive with zstd (Method 93) compression support.

    Parameters:
        output_zip:
            Path to output .zip file.

        file_entries:
            Iterable of (src_path, arcname).

        compress_policy(arcname):
            Optional; if not provided, uses default policy:
            - .dds, .bin: STORED
            - others: zstd level 3
            Returns (compress_type, compresslevel) where compress_type is:
            - 0 = STORED
            - 8 = DEFLATE  
            - 93 = zstd

        config:
            Optional ZipConfig. If provided, its compression settings are used
            as defaults when compress_policy is not specified.

        progress_callback(current, total):
            Optional; called with (index, total) for each file processed.
    """
    if config is None:
        config = ZipConfig()
    
    if compress_policy is None:
        # Determine default method based on config
        if config.compression == "deflate":
            default_method = 8  # DEFLATE
        elif config.compression == "stored":
            default_method = 0  # STORED
        else:
            default_method = 93  # ZSTD
        
        def compress_policy(arcname: str) -> Tuple[int, int]:
            low = (arcname or "").lower()
            if low.endswith((".dds", ".bin")):
                return 0, 0  # STORED (always)
            return default_method, config.compression_level

    entries = list(file_entries)
    total = len(entries)

    def report(current: int) -> None:
        if progress_callback is not None and total > 0:
            try:
                p = int(current * 100 / total)
                progress_callback(p, 100)
            except Exception:
                pass

    # Ensure output directory exists
    out_dir = os.path.dirname(os.path.abspath(output_zip))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    with _ZipWriter(
        output_zip, 
        compression=config.compression, 
        level=config.compression_level
    ) as zw:
        for i, (src_path, arcname) in enumerate(entries):
            ctype, level = compress_policy(arcname)
            zw.write_file(src_path, arcname, compress_type=ctype, compress_level=level)
            report(i + 1)

    report(total)


class ZipInfo:
    """Minimal metadata for a single entry in a ZIP archive."""

    __slots__ = (
        "filename",
        "compress_type",
        "compress_size",
        "file_size",
        "header_offset",
    )

    def __init__(
        self,
        filename: str,
        compress_type: int,
        compress_size: int,
        file_size: int,
        header_offset: int,
    ):
        self.filename = filename
        self.compress_type = compress_type
        self.compress_size = compress_size
        self.file_size = file_size
        self.header_offset = header_offset


class _ZipReader:
    """
    Low-level ZIP reader supporting Method 93 (zstd).

    Parses the Central Directory to discover entries, then reads
    individual local file headers + compressed data, decompressing
    with the correct algorithm.
    """

    SIG_LOCAL = 0x04034b50
    SIG_CENTRAL = 0x02014b50
    SIG_END = 0x06054b50

    STORED = 0
    DEFLATED = 8
    ZSTD = 93

    def __init__(self, fp):
        self._fp = fp
        self._entries: dict[str, ZipInfo] = {}
        self._namelist: List[str] = []
        self._parse()

    @staticmethod
    def is_zip(path: str) -> bool:
        try:
            with open(path, "rb") as f:
                return f.read(4) == b"PK\x03\x04"
        except OSError:
            return False

    def namelist(self) -> List[str]:
        return list(self._namelist)

    def read(self, name: str) -> bytes:
        name = name.replace("\\", "/")
        info = self._entries.get(name)
        if info is None:
            raise KeyError(name)
        return self._read_data(info)

    def open(self, name: str, mode: str = "r") -> io.BytesIO:
        return io.BytesIO(self.read(name))

    def _parse(self):
        fp = self._fp
        fp.seek(0, 2)
        end_pos = fp.tell()

        cd_offset = 0
        cd_size = 0
        cd_entries_total = 0

        for offset in range(end_pos - 22, -1, -1):
            fp.seek(offset)
            sig = struct.unpack("<I", fp.read(4))[0]
            if sig == self.SIG_END:
                # EOCD layout after sig(4): disk(2) + disk_cd(2) + entries_disk(2) + entries_total(2) + cd_size(4) + cd_offset(4) + comment_len(2)
                fp.seek(offset + 8)  # skip sig + disk number + disk with CD
                cd_entries_local, cd_entries_total = struct.unpack("<HH", fp.read(4))
                cd_size = struct.unpack("<I", fp.read(4))[0]
                cd_offset = struct.unpack("<I", fp.read(4))[0]

                if cd_entries_total == 0xFFFF or cd_offset == 0xFFFFFFFF:
                    fp.seek(offset - 20)
                    locator_sig = struct.unpack("<I", fp.read(4))[0]
                    if locator_sig == 0x06064b50:
                        zip64_eocd_offset = struct.unpack("<Q", fp.read(8))[0]
                        # ZIP64 EOCD: sig(4) + size(8) + ver(2) + ver(2) + disk(4) + disk(4) + entries(8) + entries(8) + cd_size(8) + cd_offset(8)
                        fp.seek(zip64_eocd_offset + 40)
                        cd_size = struct.unpack("<Q", fp.read(8))[0]
                        cd_offset = struct.unpack("<Q", fp.read(8))[0]
                break
        else:
            raise zipfile.BadZipFile("Not a zip file")

        fp.seek(cd_offset)
        for _ in range(cd_entries_total):
            sig = struct.unpack("<I", fp.read(4))[0]
            if sig != self.SIG_CENTRAL:
                break
            # Central dir entry (46 bytes fixed header):
            # sig(4) + ver_made(2) + ver_needed(2) + flags(2) + comp(2)
            # + time(2) + date(2) + crc(4) + comp_size(4) + uncomp_size(4)
            # + fname_len(2) + extra_len(2) + comment_len(2)
            # + disk(2) + int_attr(2) + ext_attr(4) + local_offset(4)
            ver_made = struct.unpack("<H", fp.read(2))[0]
            ver_needed = struct.unpack("<H", fp.read(2))[0]
            flags = struct.unpack("<H", fp.read(2))[0]
            compress_type = struct.unpack("<H", fp.read(2))[0]
            dos_time = struct.unpack("<H", fp.read(2))[0]
            dos_date = struct.unpack("<H", fp.read(2))[0]
            crc32 = struct.unpack("<I", fp.read(4))[0]
            comp_size = struct.unpack("<I", fp.read(4))[0]
            uncomp_size = struct.unpack("<I", fp.read(4))[0]
            fname_len = struct.unpack("<H", fp.read(2))[0]
            extra_len = struct.unpack("<H", fp.read(2))[0]
            comment_len = struct.unpack("<H", fp.read(2))[0]
            disk_num = struct.unpack("<H", fp.read(2))[0]
            int_attr = struct.unpack("<H", fp.read(2))[0]
            ext_attr = struct.unpack("<I", fp.read(4))[0]
            header_offset = struct.unpack("<I", fp.read(4))[0]
            fname_bytes = fp.read(fname_len)
            fp.seek(fp.tell() + extra_len + comment_len)

            utf_flag = bool(flags & 0x0800)
            filename = fname_bytes.decode("utf-8", errors="replace") if utf_flag else fname_bytes.decode("cp437", errors="replace")
            filename = filename.replace("\\", "/")

            info = ZipInfo(
                filename=filename,
                compress_type=compress_type,
                compress_size=comp_size,
                file_size=uncomp_size,
                header_offset=header_offset,
            )
            self._entries[filename] = info
            self._namelist.append(filename)

    def _read_data(self, info: ZipInfo) -> bytes:
        fp = self._fp
        offset = info.header_offset
        # Local header: sig(4) + ver(2) + flags(2) + comp(2) + time(2) + date(2) + crc(4) + comp_size(4) + uncomp_size(4) + fname_len(2) + extra_len(2)
        fp.seek(offset + 26)
        fname_len = struct.unpack("<H", fp.read(2))[0]
        extra_len = struct.unpack("<H", fp.read(2))[0]
        fp.seek(fp.tell() + fname_len + extra_len)

        compressed_data = fp.read(info.compress_size)

        if info.compress_type == self.STORED:
            return compressed_data
        elif info.compress_type == self.DEFLATED:
            return zlib.decompress(compressed_data, -15)
        elif info.compress_type == self.ZSTD:
            dctx = zstd.ZstdDecompressor()
            return dctx.decompress(compressed_data)
        else:
            raise zipfile.BadZipFile(
                f"Unsupported compression method {info.compress_type}"
            )


class ZipReader:
    """
    Context manager for reading ZIP archives with zstd support.

    Drop-in replacement for ``zipfile.ZipFile`` in read mode:

    ```python
    with ZipReader(path) as z:
        names = set(z.namelist())
        data = z.read("some_file.pac")
    ```
    """

    def __init__(self, path: str):
        self.path = path
        self._fh = open(path, "rb")
        self._reader: Optional[_ZipReader] = None

    @staticmethod
    def is_zip(path: str) -> bool:
        """Return *True* when the file at *path* has a valid ZIP signature."""
        try:
            with open(path, "rb") as f:
                return f.read(4) == b"PK\x03\x04"
        except OSError:
            return False

    @property
    def reader(self) -> _ZipReader:
        if self._reader is None:
            self._reader = _ZipReader(self._fh)
        return self._reader

    def namelist(self) -> List[str]:
        return self.reader.namelist()

    def read(self, name: str) -> bytes:
        return self.reader.read(name)

    def open(self, name: str, mode: str = "r") -> io.BytesIO:
        return self.reader.open(name, mode)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._fh.close()

    def __contains__(self, name: str) -> bool:
        return name.replace("\\", "/") in self.reader._entries
