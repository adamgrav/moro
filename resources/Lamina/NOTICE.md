# Character reference data

Lamina’s `src/names.blood` contains a lookup table generated from the
[CPython 3.14.10 html.entities module](https://github.com/python/cpython/blob/v3.14.10/Lib/html/entities.py).
CPython credits its HTML5 table to the WHATWG
[entities data](https://html.spec.whatwg.org/entities.json) and
[named character references](https://html.spec.whatwg.org/multipage/named-characters.html).

Copyright (c) 2001 Python Software Foundation; All Rights Reserved

The [CPython license](licenses/PYTHON.txt) accompanies the table. The
generator and reader are Lamina code under the [MIT license](LICENSE).
Retain these notices when redistributing the generated data.

Copyright © WHATWG (Apple, Google, Mozilla, Microsoft).

The [HTML Standard license](https://github.com/whatwg/html/blob/main/LICENSE)
specifies the BSD 3-Clause License for portions incorporated into source
code. The complete [WHATWG text](licenses/WHATWG.txt) is included alongside
the CPython terms.

## How the table was made

The repository’s `entities.py` selects the 2,125 semicolon-terminated
entries from `html.entities.html5`. It drops the final semicolon from
each key and groups the spellings by length and four byte positions into
2,048 buckets. An exact match on the name and its length determines
the result. Six common names have direct comparisons. Both paths use
the same input data. The values are Unicode scalar numbers. There are
2,032 single-scalar results and 93 pairs. The parser checks the terminator
before lookup. CPython code does not run when Lamina reads a page.

The table header fingerprints the selected data before stripping
semicolons. To reproduce that SHA-256, serialize the mapping with
`json.dumps(complete, sort_keys=True, ensure_ascii=True, separators=(",", ":"))`
and hash its ASCII bytes without a trailing newline. Run
`python3 -B entities.py --check` at the source root to verify the generated
file byte for byte.
