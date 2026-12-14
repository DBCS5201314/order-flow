"""Preserve original characters that Qt displays in normalized form.

Qt maps CRLF/CR/Unicode paragraph breaks to LF and NBSP to space in
QPlainTextEdit.toPlainText(). Apply changes to the original string so merely
editing elsewhere never silently rewrites those existing characters.
"""


def display_map(raw):
    chars, bounds = [], [0]
    index = 0
    while index < len(raw):
        char = raw[index]
        if char == '\r' and index+1 < len(raw) and raw[index+1] == '\n':
            index += 2
            char = '\n'
        else:
            index += 1
            if char in '\r\u2028\u2029': char = '\n'
            elif char == '\u00a0': char = ' '
        chars.append(char)
        bounds.append(index)
    return ''.join(chars),bounds


def preserve_edit(raw,new_display):
    if not any(char in raw for char in ('\r','\u2028','\u2029','\u00a0')):
        return new_display
    old,bounds = display_map(raw)
    if old == new_display:
        return raw
    newline = '\r\n' if '\r\n' in raw else '\n'
    prefix = 0
    limit = min(len(old),len(new_display))
    while prefix < limit and old[prefix] == new_display[prefix]:
        prefix += 1
    suffix = 0
    while suffix < limit-prefix and old[len(old)-1-suffix] == new_display[len(new_display)-1-suffix]:
        suffix += 1
    old_end = len(old)-suffix
    new_end = len(new_display)-suffix
    return (raw[:bounds[prefix]] + new_display[prefix:new_end].replace('\n',newline)
            + raw[bounds[old_end]:])
