"""
Standalone JobSpy smoke test for CareerPilot.

Searches Data Analyst jobs in India across Indeed, LinkedIn, Glassdoor,
and Google Jobs — one source at a time so a single failure cannot stop the rest.
Does not touch FastAPI, the database, or discovery services.
"""

from __future__ import annotations

from jobspy import scrape_jobs
from jobspy.model import Site

SEARCH_TERM = "Data Analyst"
LOCATION = "India"
RESULTS_WANTED = 10
COUNTRY_INDEED = "India"

# Sources requested for this test that exist in the installed JobSpy version
REQUESTED_SOURCES = ["indeed", "linkedin", "glassdoor", "google"]


def supported_sources() -> list[str]:
    available = {site.value for site in Site}
    return [name for name in REQUESTED_SOURCES if name in available]


def unsupported_sources() -> list[str]:
    available = {site.value for site in Site}
    return [name for name in REQUESTED_SOURCES if name not in available]


def print_job_rows(jobs) -> None:
    """Print key fields for each returned job."""
    for index, row in jobs.iterrows():
        title = row.get("title")
        company = row.get("company")
        location = row.get("location")
        job_url = row.get("job_url")
        description = row.get("description")

        print(f"\n  [{index + 1}]")
        print(f"  title      : {title}")
        print(f"  company    : {company}")
        print(f"  location   : {location}")
        print(f"  job_url    : {job_url}")
        if description is None or (isinstance(description, float) and str(description) == "nan"):
            print("  description: (not available)")
        else:
            text = str(description).strip().replace("\n", " ")
            preview = text[:300] + ("..." if len(text) > 300 else "")
            print(f"  description: {preview or '(empty)'}")


def scrape_one_source(site: str):
    """
    Scrape a single source and return (jobs_dataframe_or_None, error_or_None).
    """
    kwargs = {
        "site_name": [site],
        "search_term": SEARCH_TERM,
        "location": LOCATION,
        "results_wanted": RESULTS_WANTED,
        "country_indeed": COUNTRY_INDEED,
        "verbose": 1,
    }

    # Google Jobs uses google_search_term as its primary filter
    if site == "google":
        kwargs["google_search_term"] = f"{SEARCH_TERM} jobs in {LOCATION}"

    try:
        jobs = scrape_jobs(**kwargs)
        return jobs, None
    except Exception as exc:  # isolate source failures
        return None, exc


def main() -> None:
    print("CareerPilot JobSpy standalone test")
    print(f"Search term : {SEARCH_TERM}")
    print(f"Location    : {LOCATION}")
    print(f"Per source  : {RESULTS_WANTED}")
    print(f"JobSpy sites available: {[s.value for s in Site]}")

    unsupported = unsupported_sources()
    if unsupported:
        print(f"\nUnsupported by this JobSpy version (skipped): {unsupported}")

    sources = supported_sources()
    print(f"\nTesting sources: {sources}\n")

    successes: list[str] = []
    failures: dict[str, str] = {}
    empty: list[str] = []
    all_jobs = []

    for site in sources:
        print("=" * 72)
        print(f"Source: {site}")
        print("=" * 72)

        jobs, error = scrape_one_source(site)

        if error is not None:
            failures[site] = f"{type(error).__name__}: {error}"
            print(f"FAILED: {failures[site]}")
            continue

        count = 0 if jobs is None else len(jobs)
        if count == 0:
            empty.append(site)
            print("OK but returned 0 jobs (blocked, filtered, or no matches).")
            continue

        successes.append(site)
        all_jobs.append((site, jobs))
        print(f"OK — returned {count} job(s)")
        print_job_rows(jobs)

    total = sum(len(jobs) for _, jobs in all_jobs)

    print("\n" + "=" * 72)
    print("SUMMARY")
    print("=" * 72)
    print(f"Total jobs collected: {total}")
    print(f"Sources with jobs   : {successes or ['(none)']}")
    print(f"Sources with 0 jobs : {empty or ['(none)']}")
    print(f"Sources that failed : {list(failures.keys()) or ['(none)']}")
    for site, message in failures.items():
        print(f"  - {site}: {message}")


if __name__ == "__main__":
    main()
