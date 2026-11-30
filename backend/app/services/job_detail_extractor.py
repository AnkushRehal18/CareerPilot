"""
Generic job-page detail extraction.

Priority:
1. JSON-LD JobPosting structured data
2. HTML metadata
3. Common job-page HTML selectors / heuristics

No company-specific scrapers. LLM extraction is intentionally not required.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


@dataclass
class ExtractedJobDetails:
    description: str | None = None
    apply_url: str | None = None
    salary: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    skills: str | None = None  # comma-separated
    qualifications: str | None = None
    education: str | None = None
    experience_min: float | None = None
    experience_max: float | None = None
    employment_type: str | None = None
    workplace_type: str | None = None  # remote | hybrid | onsite
    extraction_sources: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def has_any_data(self) -> bool:
        for key, value in self.to_dict().items():
            if key == "extraction_sources":
                continue
            if value is None or value == "":
                continue
            return True
        return False


def extract_job_details(html: str, page_url: str) -> ExtractedJobDetails:
    """Extract enrichment fields from HTML using layered strategies."""
    soup = BeautifulSoup(html, "html.parser")
    details = ExtractedJobDetails()

    _apply_json_ld(soup, details, page_url)
    _apply_meta(soup, details, page_url)
    _apply_html_heuristics(soup, details, page_url)
    _apply_from_description_text(details)

    return _finalize_details(details, page_url)


def extract_json_ld_details(html: str, page_url: str) -> ExtractedJobDetails:
    """Tier 2: schema.org JobPosting / application/ld+json only."""
    soup = BeautifulSoup(html, "html.parser")
    details = ExtractedJobDetails()
    _apply_json_ld(soup, details, page_url)
    return _finalize_details(details, page_url)


def extract_html_generic_details(html: str, page_url: str) -> ExtractedJobDetails:
    """Tier 3: meta tags, Open Graph, semantic HTML heuristics (no JSON-LD)."""
    soup = BeautifulSoup(html, "html.parser")
    details = ExtractedJobDetails()
    _apply_meta(soup, details, page_url)
    _apply_html_heuristics(soup, details, page_url)
    _apply_from_description_text(details)
    return _finalize_details(details, page_url)


def _finalize_details(details: ExtractedJobDetails, page_url: str) -> ExtractedJobDetails:
    details.description = _clean_text(details.description, max_len=50000)
    details.qualifications = _clean_text(details.qualifications, max_len=10000)
    details.education = _clean_text(details.education, max_len=500)
    details.skills = _normalize_skills(details.skills)
    details.employment_type = _normalize_employment_type(details.employment_type)
    details.workplace_type = _normalize_workplace_type(details.workplace_type)
    if details.apply_url:
        details.apply_url = urljoin(page_url, details.apply_url.strip())
    return details


def extract_from_description(text: str | None) -> ExtractedJobDetails:
    """
    Extract structured fields from an already-saved job description.

    Does not invent data. Leaves `description` unset on the result so callers
    never rewrite the stored Job.description via set-if-empty apply.
    """
    details = ExtractedJobDetails()
    if not text or not str(text).strip():
        return details

    # Heuristics read details.description; clear it before return.
    details.description = str(text)
    _apply_from_description_text(details)
    details.qualifications = _clean_text(details.qualifications, max_len=10000)
    details.education = _clean_text(details.education, max_len=500)
    details.skills = _normalize_skills(details.skills)
    details.employment_type = _normalize_employment_type(details.employment_type)
    details.workplace_type = _normalize_workplace_type(details.workplace_type)
    details.description = None
    if details.has_any_data() and "description" not in details.extraction_sources:
        details.extraction_sources.append("description")
    return details


def _apply_from_description_text(details: ExtractedJobDetails) -> None:
    """Fill remaining fields from description when boards bury details in JSON-LD HTML."""
    text = details.description
    if not text:
        return
    used = False
    if details.experience_min is None and details.experience_max is None:
        exp_min, exp_max = _experience_from_text(text)
        if exp_min is not None or exp_max is not None:
            details.experience_min = exp_min
            details.experience_max = exp_max
            used = True
    if details.salary is None and details.salary_min is None:
        salary_info = _salary_from_text(text)
        if salary_info:
            _merge_salary(details, salary_info)
            used = True
    if not details.employment_type:
        emp = _employment_from_text(text)
        if emp:
            details.employment_type = emp
            used = True
    if not details.workplace_type:
        wp = _infer_workplace_from_text(text)
        if wp:
            details.workplace_type = wp
            used = True
    if not details.skills:
        skills = _skills_from_text(text)
        if skills:
            details.skills = skills
            used = True
    if not details.education:
        edu = _education_from_text(text)
        if edu:
            details.education = edu
            used = True
    if not details.qualifications:
        quals = _qualifications_from_text(text)
        if quals:
            details.qualifications = quals
            used = True
    if used and "description" not in details.extraction_sources:
        details.extraction_sources.append("description")


def _apply_json_ld(soup: BeautifulSoup, details: ExtractedJobDetails, page_url: str) -> None:
    scripts = soup.find_all("script", attrs={"type": lambda t: t and "ld+json" in t.lower()})
    postings: list[dict[str, Any]] = []
    for script in scripts:
        raw = script.string or script.get_text() or ""
        raw = raw.strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            # Some pages embed multiple JSON objects; try a loose salvage
            try:
                data = json.loads(raw.replace("\n", " "))
            except json.JSONDecodeError:
                continue
        postings.extend(_find_job_postings(data))

    if not postings:
        return

    posting = postings[0]
    details.extraction_sources.append("json-ld")

    if not details.description:
        desc = posting.get("description")
        if isinstance(desc, str) and desc.strip():
            # JSON-LD descriptions are often HTML
            details.description = BeautifulSoup(desc, "html.parser").get_text("\n", strip=True)

    if not details.apply_url:
        apply = (
            posting.get("directApply")
            or posting.get("url")
            or _dig(posting, "applicationContact", "url")
        )
        if isinstance(apply, str) and apply.startswith("http"):
            details.apply_url = apply
        elif apply is True:
            # Boolean directApply — keep looking in HTML for the real link
            pass

    salary_info = _parse_salary(posting.get("baseSalary") or posting.get("estimatedSalary"))
    _merge_salary(details, salary_info)

    if not details.employment_type:
        emp = posting.get("employmentType")
        if isinstance(emp, list):
            emp = ", ".join(str(x) for x in emp if x)
        if isinstance(emp, str) and emp.strip():
            details.employment_type = emp

    if not details.skills:
        skills = posting.get("skills") or posting.get("skillsRequired") or posting.get("knowsAbout")
        details.skills = _skills_from_value(skills)

    if not details.education:
        edu = posting.get("educationRequirements")
        details.education = _text_from_requirement(edu)

    if not details.qualifications:
        quals = posting.get("qualifications") or posting.get("responsibility")
        details.qualifications = _text_from_requirement(quals)

    exp = posting.get("experienceRequirements") or posting.get("experienceRange")
    exp_min, exp_max = _parse_experience(exp)
    if details.experience_min is None:
        details.experience_min = exp_min
    if details.experience_max is None:
        details.experience_max = exp_max

    if not details.workplace_type:
        loc_type = posting.get("jobLocationType")
        if isinstance(loc_type, str) and "TELECOMMUTE" in loc_type.upper():
            details.workplace_type = "remote"
        else:
            details.workplace_type = _infer_workplace_from_text(
                " ".join(
                    filter(
                        None,
                        [
                            details.description or "",
                            str(posting.get("jobLocation") or ""),
                            str(posting.get("applicantLocationRequirements") or ""),
                        ],
                    )
                )
            )


def _apply_meta(soup: BeautifulSoup, details: ExtractedJobDetails, page_url: str) -> None:
    used = False

    if not details.description:
        for key in ("description", "og:description", "twitter:description"):
            content = _meta_content(soup, key)
            if content and len(content) > 40:
                details.description = content
                used = True
                break

    if not details.apply_url:
        canonical = soup.find("link", rel=lambda v: v and "canonical" in str(v).lower())
        if canonical and canonical.get("href"):
            href = canonical["href"]
            if "apply" in href.lower():
                details.apply_url = urljoin(page_url, href)
                used = True

    if used and "meta" not in details.extraction_sources:
        details.extraction_sources.append("meta")


def _apply_html_heuristics(
    soup: BeautifulSoup, details: ExtractedJobDetails, page_url: str
) -> None:
    used = False

    if not details.description:
        for selector in (
            "[itemprop=description]",
            ".jobsearch-jobDescriptionText",
            "#jobDescriptionText",
            ".job-description",
            ".jobDescription",
            ".description__text",
            "[data-testid=jobDescription]",
            "#job-details",
            "article .description",
            "main article",
        ):
            node = soup.select_one(selector)
            if node:
                text = node.get_text("\n", strip=True)
                if text and len(text) > 80:
                    details.description = text
                    used = True
                    break

    if not details.apply_url:
        apply_url = _find_apply_url(soup, page_url)
        if apply_url:
            details.apply_url = apply_url
            used = True

    page_text = soup.get_text(" ", strip=True)

    if details.salary is None and details.salary_min is None:
        salary_info = _salary_from_text(page_text)
        if salary_info:
            _merge_salary(details, salary_info)
            used = True

    if details.experience_min is None and details.experience_max is None:
        exp_min, exp_max = _experience_from_text(page_text)
        if exp_min is not None or exp_max is not None:
            details.experience_min = exp_min
            details.experience_max = exp_max
            used = True

    if not details.employment_type:
        emp = _employment_from_text(page_text)
        if emp:
            details.employment_type = emp
            used = True

    if not details.workplace_type:
        wp = _infer_workplace_from_text(page_text)
        if wp:
            details.workplace_type = wp
            used = True

    if not details.skills:
        skills = _skills_from_text(page_text)
        if skills:
            details.skills = skills
            used = True

    if not details.education:
        edu = _education_from_text(page_text)
        if edu:
            details.education = edu
            used = True

    if not details.qualifications:
        quals = _qualifications_block(soup)
        if quals:
            details.qualifications = quals
            used = True

    if used and "html" not in details.extraction_sources:
        details.extraction_sources.append("html")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _find_job_postings(data: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            types = node.get("@type") or node.get("type")
            type_list = types if isinstance(types, list) else [types]
            if any(isinstance(t, str) and t.lower() == "jobposting" for t in type_list):
                found.append(node)
            graph = node.get("@graph")
            if graph is not None:
                walk(graph)
            for value in node.values():
                if isinstance(value, (dict, list)):
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return found


def _dig(obj: Any, *keys: str) -> Any:
    cur = obj
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def _meta_content(soup: BeautifulSoup, key: str) -> str | None:
    tag = soup.find("meta", attrs={"name": key}) or soup.find(
        "meta", attrs={"property": key}
    )
    if tag and tag.get("content"):
        return str(tag["content"]).strip()
    return None


def _find_apply_url(soup: BeautifulSoup, page_url: str) -> str | None:
    patterns = (
        "apply",
        "application",
        "easy-apply",
        "indeedapply",
        "job_apply",
    )
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        text = (a.get_text(" ", strip=True) or "").lower()
        aria = (a.get("aria-label") or "").lower()
        combined = f"{href} {text} {aria}".lower()
        if any(p in combined for p in patterns):
            if href.startswith("#") or href.lower().startswith("javascript:"):
                continue
            absolute = urljoin(page_url, href)
            if absolute.startswith("http"):
                return absolute

    for btn in soup.find_all(["button", "a"], attrs={"data-href": True}):
        href = str(btn["data-href"]).strip()
        if "apply" in href.lower():
            absolute = urljoin(page_url, href)
            if absolute.startswith("http"):
                return absolute

    form = soup.find("form", attrs={"action": True})
    if form:
        action = str(form["action"])
        if "apply" in action.lower():
            absolute = urljoin(page_url, action)
            if absolute.startswith("http"):
                return absolute
    return None


def _parse_salary(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return {"salary_min": float(value), "salary_max": float(value)}
    if isinstance(value, str):
        return _salary_from_text(value)
    if not isinstance(value, dict):
        return None

    currency = value.get("currency")
    amount = value.get("value")
    if isinstance(amount, dict):
        unit = amount.get("unitText") or value.get("unitText")
        mn = amount.get("minValue", amount.get("value"))
        mx = amount.get("maxValue", amount.get("value"))
        result: dict[str, Any] = {}
        if currency:
            result["salary_currency"] = str(currency)
        if mn is not None:
            try:
                result["salary_min"] = float(mn)
            except (TypeError, ValueError):
                pass
        if mx is not None:
            try:
                result["salary_max"] = float(mx)
            except (TypeError, ValueError):
                pass
        if result.get("salary_min") is not None or result.get("salary_max") is not None:
            parts = []
            if result.get("salary_currency"):
                parts.append(str(result["salary_currency"]))
            if result.get("salary_min") is not None and result.get("salary_max") is not None:
                parts.append(
                    f"{_format_amount(result['salary_min'])}-{_format_amount(result['salary_max'])}"
                )
            elif result.get("salary_min") is not None:
                parts.append(_format_amount(result["salary_min"]))
            if unit:
                parts.append(f"/{unit}")
            result["salary"] = " ".join(parts).strip()
            return result
    return None


def _format_amount(value: float) -> str:
    """Human-readable amount without scientific notation."""
    if value == int(value) and abs(value) < 1e15:
        return f"{int(value):,}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _merge_salary(details: ExtractedJobDetails, salary_info: dict[str, Any] | None) -> None:
    if not salary_info:
        return
    if details.salary is None and salary_info.get("salary"):
        details.salary = salary_info["salary"]
    if details.salary_min is None and salary_info.get("salary_min") is not None:
        details.salary_min = salary_info["salary_min"]
    if details.salary_max is None and salary_info.get("salary_max") is not None:
        details.salary_max = salary_info["salary_max"]
    if details.salary_currency is None and salary_info.get("salary_currency"):
        details.salary_currency = salary_info["salary_currency"]


def _salary_from_text(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    # INR / ₹ / $ / USD patterns
    patterns = [
        re.compile(
            r"(?P<currency>INR|USD|EUR|GBP|₹|\$)\s*"
            r"(?P<min>[\d,]+(?:\.\d+)?)\s*[-–to]+\s*"
            r"(?P<currency2>INR|USD|EUR|GBP|₹|\$)?\s*"
            r"(?P<max>[\d,]+(?:\.\d+)?)"
            r"(?:\s*/?\s*(?P<unit>year|yearly|month|monthly|hour|hourly|annum|pa))?",
            re.I,
        ),
        re.compile(
            r"(?P<min>[\d,]+(?:\.\d+)?)\s*[-–]\s*(?P<max>[\d,]+(?:\.\d+)?)\s*"
            r"(?P<currency>INR|USD|EUR|GBP)"
            r"(?:\s*/?\s*(?P<unit>year|yearly|month|monthly|hour|hourly|annum))?",
            re.I,
        ),
    ]
    for pattern in patterns:
        match = pattern.search(text.replace("\xa0", " "))
        if not match:
            continue
        groups = match.groupdict()
        currency = groups.get("currency") or groups.get("currency2")
        if currency == "₹":
            currency = "INR"
        if currency == "$":
            currency = "USD"
        try:
            mn = float(groups["min"].replace(",", ""))
            mx = float(groups["max"].replace(",", ""))
        except (KeyError, ValueError, TypeError):
            continue
        unit = groups.get("unit")
        salary = f"{currency or ''}{_format_amount(mn)}-{_format_amount(mx)}"
        if unit:
            # Normalize yearly → year for consistent human-readable strings
            unit_norm = unit.lower()
            if unit_norm in {"yearly", "annum", "pa"}:
                unit_norm = "year"
            elif unit_norm == "monthly":
                unit_norm = "month"
            elif unit_norm == "hourly":
                unit_norm = "hour"
            salary += f"/{unit_norm}"
        return {
            "salary": salary.strip(),
            "salary_min": mn,
            "salary_max": mx,
            "salary_currency": currency.upper() if currency else None,
        }
    return None


def _parse_experience(value: Any) -> tuple[float | None, float | None]:
    if value is None:
        return None, None
    if isinstance(value, (int, float)):
        return float(value), float(value)
    if isinstance(value, dict):
        mn = value.get("monthsOfExperience") or value.get("minValue") or value.get("value")
        mx = value.get("maxValue")
        try:
            mn_f = float(mn) if mn is not None else None
        except (TypeError, ValueError):
            mn_f = None
        try:
            mx_f = float(mx) if mx is not None else None
        except (TypeError, ValueError):
            mx_f = None
        # Schema.org monthsOfExperience is months — convert to years if large
        if mn_f is not None and mn_f > 30:
            mn_f = round(mn_f / 12, 1)
        if mx_f is not None and mx_f > 30:
            mx_f = round(mx_f / 12, 1)
        if mn_f is not None or mx_f is not None:
            return mn_f, mx_f
        return _experience_from_text(str(value))
    if isinstance(value, str):
        return _experience_from_text(value)
    return None, None


def _experience_from_text(text: str) -> tuple[float | None, float | None]:
    if not text:
        return None, None
    # Use \byears?\b so "yearly" salary intervals are not treated as experience.
    patterns = [
        re.compile(
            r"(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)\s*\+?\s*\byears?\b",
            re.I,
        ),
        re.compile(r"(\d+(?:\.\d+)?)\s*\+\s*\byears?\b", re.I),
        re.compile(r"minimum\s+of\s+(\d+(?:\.\d+)?)\s*\byears?\b", re.I),
        re.compile(r"at\s+least\s+(\d+(?:\.\d+)?)\s*\byears?\b", re.I),
        re.compile(r"(\d+(?:\.\d+)?)\s*\byears?\b\s+(?:of\s+)?experience", re.I),
    ]
    for pattern in patterns:
        match = pattern.search(text)
        if not match:
            continue
        nums = [float(g) for g in match.groups() if g is not None]
        if len(nums) >= 2:
            return nums[0], nums[1]
        if len(nums) == 1:
            return nums[0], None
    return None, None


def _skills_from_value(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, str):
                parts.append(item.strip())
            elif isinstance(item, dict):
                name = item.get("name") or item.get("skill") or item.get("text")
                if name:
                    parts.append(str(name).strip())
        return ", ".join(p for p in parts if p) or None
    if isinstance(value, dict):
        name = value.get("name") or value.get("skill")
        return str(name).strip() if name else None
    return None


def _skills_from_text(text: str) -> str | None:
    common = [
        "Python",
        "SQL",
        "Excel",
        "Tableau",
        "Power BI",
        "R",
        "Java",
        "JavaScript",
        "TypeScript",
        "React",
        "AWS",
        "Azure",
        "Spark",
        "Hadoop",
        "Pandas",
        "NumPy",
        "Machine Learning",
        "Data Analysis",
        "ETL",
        "Snowflake",
        "Looker",
        "Kafka",
        "Docker",
        "Kubernetes",
        "Git",
    ]
    found = [skill for skill in common if re.search(rf"\b{re.escape(skill)}\b", text, re.I)]
    return ", ".join(dict.fromkeys(found)) if found else None


def _education_from_text(text: str) -> str | None:
    patterns = [
        r"Bachelor'?s(?:\s+degree)?(?:\s+in\s+[A-Za-z &/]+)?",
        r"Master'?s(?:\s+degree)?(?:\s+in\s+[A-Za-z &/]+)?",
        r"B\.?Tech\.?(?:\s+in\s+[A-Za-z &/]+)?",
        r"M\.?Tech\.?(?:\s+in\s+[A-Za-z &/]+)?",
        r"MBA",
        r"Ph\.?D\.?",
        r"Bachelor of [A-Za-z &]+",
        r"Master of [A-Za-z &]+",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            return match.group(0).strip()
    return None


def _employment_from_text(text: str) -> str | None:
    """
    Infer employment type from description text.

    Internship matches only when evidence refers to the role itself — bare
    mentions of "intern" / "internship" in benefits or mentoring blurbs are
    ignored (avoids false positives like classifying a principal role as internship).
    """
    if not text or not text.strip():
        return None

    # Prefer explicitly labeled employment/job type lines
    labeled = [
        (
            r"(?i)(?:employment\s*type|job\s*type|position\s*type|work\s*type|"
            r"type\s+of\s+(?:employment|role|position))\s*[:\-–]?\s*"
            r"full[-\s]?time",
            "fulltime",
        ),
        (
            r"(?i)(?:employment\s*type|job\s*type|position\s*type|work\s*type|"
            r"type\s+of\s+(?:employment|role|position))\s*[:\-–]?\s*"
            r"part[-\s]?time",
            "parttime",
        ),
        (
            r"(?i)(?:employment\s*type|job\s*type|position\s*type|work\s*type|"
            r"type\s+of\s+(?:employment|role|position))\s*[:\-–]?\s*"
            r"contract",
            "contract",
        ),
        (
            r"(?i)(?:employment\s*type|job\s*type|position\s*type|work\s*type|"
            r"type\s+of\s+(?:employment|role|position))\s*[:\-–]?\s*"
            r"intern(?:ship)?",
            "internship",
        ),
        (
            r"(?i)(?:employment\s*type|job\s*type|position\s*type|work\s*type|"
            r"type\s+of\s+(?:employment|role|position))\s*[:\-–]?\s*"
            r"temporary",
            "temporary",
        ),
        (
            r"(?i)Employment:\s*Full[-\s]?time",
            "fulltime",
        ),
        (
            r"(?i)Employment:\s*Part[-\s]?time",
            "parttime",
        ),
        (
            r"(?i)Employment:\s*Contract",
            "contract",
        ),
        (
            r"(?i)Employment:\s*Intern(?:ship)?",
            "internship",
        ),
    ]
    for pattern, label in labeled:
        if re.search(pattern, text):
            return label

    # Generic mentions — internship requires role-context, not a bare word
    mapping = [
        (r"(?i)\bfull[-\s]?time\b", "fulltime"),
        (r"(?i)\bpart[-\s]?time\b", "parttime"),
        (r"(?i)\bcontract\b", "contract"),
        (
            r"(?i)(?:\bthis\s+is\s+an?\s+intern(?:ship)?\b|"
            r"\b(?:an?\s+)?intern(?:ship)?\s+(?:position|role|opportunity|program|opening)\b|"
            r"\bhiring\s+(?:an?\s+)?interns?(?:\s+for\b|\s*$)|"
            r"\bwe\s+are\s+(?:an?\s+)?intern(?:ship)?[- ](?:only\s+)?(?:role|position))",
            "internship",
        ),
        (r"(?i)\btemporary\b", "temporary"),
    ]
    for pattern, label in mapping:
        if re.search(pattern, text):
            return label
    return None


def _infer_workplace_from_text(text: str) -> str | None:
    if not text:
        return None
    lower = text.lower()
    if re.search(r"\bhybrid\b", lower):
        return "hybrid"
    if re.search(r"\b(remote|work from home|wfh|telecommute)\b", lower):
        return "remote"
    if re.search(r"\b(on[-\s]?site|in[-\s]?office|office[-\s]?based)\b", lower):
        return "onsite"
    return None


def _qualifications_block(soup: BeautifulSoup) -> str | None:
    headings = soup.find_all(re.compile("^h[1-6]$"))
    for heading in headings:
        title = heading.get_text(" ", strip=True).lower()
        if any(k in title for k in ("qualification", "requirement", "what you", "must have")):
            parts: list[str] = []
            for sibling in heading.find_next_siblings():
                if sibling.name and re.match(r"^h[1-6]$", sibling.name):
                    break
                text = sibling.get_text("\n", strip=True)
                if text:
                    parts.append(text)
                if len("\n".join(parts)) > 4000:
                    break
            if parts:
                return "\n".join(parts)[:4000]
    return None


def _qualifications_from_text(text: str) -> str | None:
    """Pull an explicit qualifications/requirements section from plain/markdown text."""
    if not text or not text.strip():
        return None
    pattern = re.compile(
        r"(?is)(?:^|\n)\s*"
        r"(?:required\s+qualifications?|preferred\s+qualifications?|qualifications?|"
        r"requirements?|must[- ]haves?|what\s+you(?:'ll|\s+will)?\s+need|"
        r"what\s+we(?:'re|\s+are)\s+looking\s+for)\s*[:\-]?\s*\n+"
        r"(.+?)"
        r"(?=\n\s*(?:preferred\s+qualifications?|benefits|about\s+(?:us|the\s+company)|"
        r"what\s+we\s+offer|responsibilities|key\s+responsibilities|role\s+overview|"
        r"equal\s+opportunity)\b|\Z)"
    )
    match = pattern.search(text)
    if not match:
        return None
    block = match.group(1).strip()
    if len(block) < 20:
        return None
    return block[:4000]


def _text_from_requirement(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return BeautifulSoup(value, "html.parser").get_text("\n", strip=True) or None
    if isinstance(value, dict):
        for key in ("description", "credentialCategory", "name", "text"):
            if value.get(key):
                return str(value[key]).strip()
    if isinstance(value, list):
        parts = [_text_from_requirement(v) for v in value]
        joined = "\n".join(p for p in parts if p)
        return joined or None
    return None


def _normalize_skills(value: str | None) -> str | None:
    if not value:
        return None
    parts = [p.strip() for p in re.split(r"[,;|\n]+", value) if p.strip()]
    # de-dupe case-insensitively
    seen: set[str] = set()
    out: list[str] = []
    for part in parts:
        key = part.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(part)
    return ", ".join(out) if out else None


def _normalize_employment_type(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip().lower().replace("_", "").replace(" ", "")
    mapping = {
        "fulltime": "fulltime",
        "full-time": "fulltime",
        "parttime": "parttime",
        "part-time": "parttime",
        "contract": "contract",
        "contractor": "contract",
        "temporary": "temporary",
        "internship": "internship",
        "intern": "internship",
    }
    for key, label in mapping.items():
        if key.replace("-", "") in cleaned.replace("-", ""):
            return label
    return value.strip()[:100]


def _normalize_workplace_type(value: str | None) -> str | None:
    if not value:
        return None
    lower = value.strip().lower()
    if "hybrid" in lower:
        return "hybrid"
    if any(x in lower for x in ("remote", "telecommute", "wfh")):
        return "remote"
    if any(x in lower for x in ("onsite", "on-site", "office")):
        return "onsite"
    return None


def _clean_text(value: str | None, *, max_len: int) -> str | None:
    if not value:
        return None
    text = re.sub(r"\n{3,}", "\n\n", value).strip()
    if not text:
        return None
    return text[:max_len]
