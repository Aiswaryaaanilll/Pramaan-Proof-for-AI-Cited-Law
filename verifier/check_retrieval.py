"""Check that lookup(), search() and get_para() do what verify() needs.

python -m verifier.check_retrieval "<citation in the index>" <a paragraph number in that case>
"""
import sys
from concurrent.futures import ThreadPoolExecutor

from .retrieval import get_para, lookup, search

ALL = 10_000


def problems(citation: str, para_no: int) -> list[str]:
    found = []

    def check(name, test):
        try:
            if not test():
                found.append(name)
        except Exception as error:
            found.append(f"{name} ({type(error).__name__}: {error})")

    check("lookup() returns [] for an unknown citation", lambda: lookup("(1900) NO SUCH CASE 0") == [])
    try:
        ids = lookup(citation)
    except Exception as error:
        return [*found, f"lookup() finds the citation ({type(error).__name__}: {error})"]
    if len(ids) != 1:
        return [*found, f"lookup() returns exactly one case_id for this citation (got {ids})"]

    case = ids[0]
    text = "The Court's \"holding\" on delay (sufficient cause) - 90 days?"
    check("lookup() ignores a ', para 12' ending", lambda: lookup(f"{citation}, para {para_no}") == ids)
    check("search() returns only paragraphs of the given case",
          lambda: all(p.case_id == case for p in search(text, case, ALL)))
    check("search() returns at most k paragraphs", lambda: len(search(text, case, 2)) <= 2)
    check("search() finds a paragraph from its own words",
          lambda: para_no in [p.para_no for p in search(get_para(case, para_no).text, case, 5)])
    check("get_para() returns the paragraph asked for",
          lambda: (lambda p: (p.case_id, p.para_no))(get_para(case, para_no)) == (case, para_no))
    check("get_para() returns None for a missing paragraph", lambda: get_para(case, 999_999) is None)
    check("search() accepts Hindi text", lambda: search("देरी माफ", case, ALL) is not None)
    check("search() never returns the same paragraph number twice in one case",
          lambda: len({p.para_no for p in search(text, case, ALL)}) == len(search(text, case, ALL)))
    check("search() works with case_id=None", lambda: search(text, None, 3) is not None)

    def in_threads():
        with ThreadPoolExecutor(3) as pool:
            jobs = pool.map(lambda _: (search(text, case, 3), get_para(case, para_no)), range(6))
            return len(list(jobs)) == 6

    check("search() and get_para() work from several threads at once", in_threads)
    return found


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    found = problems(sys.argv[1], int(sys.argv[2]))
    if found:
        sys.exit("Not ready. These failed:\n- " + "\n- ".join(found))
    print("Ready: lookup(), search() and get_para() do what verify() needs.")


if __name__ == "__main__":
    main()
