import codecs


def read_text_file(file_path: str) -> str:
    """
    Read a text file saved by any common editor.
    """
    with open(file_path, "rb") as file:
        data = file.read()

    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ["utf-16"]
    else:
        # Windows programs often save text as cp1252.
        encodings = ["utf-8-sig", "cp1252"]

    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue

        if "\0" not in text:
            return text.replace("\r\n", "\n").replace("\r", "\n")

    raise ValueError("This does not look like a text file")
