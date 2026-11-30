"""
Deterministic candidate profile extraction from resume text.

No LLM / paid APIs. Prefer null/empty over invented values.
"""

from __future__ import annotations

import re
from collections import OrderedDict

from app.schemas.profile import (
    CandidateProfileData,
    CertificationEntry,
    EducationEntry,
    EmploymentEntry,
    ProjectEntry,
    SkillsBucket,
)

EMAIL_RE = re.compile(
    r"\b([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})\b"
)
PHONE_RE = re.compile(
    r"(?:(?:\+|00)?91[\s\-]?)?(?:\(?0?\d{2,5}\)?[\s\-]?)?\d{5}[\s\-]?\d{5}"
    r"|(?:\+?1[\s\-]?)?(?:\(?\d{3}\)?[\s\-]?)\d{3}[\s\-]?\d{4}"
    r"|(?:\+|00)\d{1,3}[\s\-]?\d{6,12}"
)
LINKEDIN_RE = re.compile(
    r"(https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9\-_%]+/?)",
    re.I,
)
GITHUB_RE = re.compile(
    r"(https?://(?:www\.)?github\.com/[A-Za-z0-9\-]+/?)",
    re.I,
)
URL_RE = re.compile(r"(https?://[^\s<>\)\]\"]+)", re.I)

SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": (
        "summary",
        "professional summary",
        "profile",
        "about",
        "objective",
        "career objective",
    ),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "employment history",
        "work history",
    ),
    "education": ("education", "academic", "academics", "qualifications"),
    "skills": (
        "skills",
        "technical skills",
        "core skills",
        "key skills",
        "technologies",
        "tech stack",
    ),
    "projects": ("projects", "personal projects", "academic projects", "key projects"),
    "certifications": (
        "certifications",
        "certificates",
        "licenses",
        "licenses & certifications",
    ),
}

DEGREE_RE = re.compile(
    r"\b("
    r"B\.?Tech|B\.?E\.?|B\.?Sc|B\.?S\.?|B\.?A\.?|Bachelors?(?:\s+of\s+\w+)?"
    r"|M\.?Tech|M\.?E\.?|M\.?Sc|M\.?S\.?|M\.?A\.?|Masters?(?:\s+of\s+\w+)?"
    r"|MBA|MCA|Ph\.?D\.?|Doctorate|Diploma|Associate"
    r")\b",
    re.I,
)
YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
MARKS_RE = re.compile(
    r"(?:CGPA|GPA|Percentage|Marks?)\s*[:=]?\s*([0-9]+(?:\.[0-9]+)?%?)",
    re.I,
)
EXPERIENCE_YEARS_RE = re.compile(
    r"(?:(?:over|about|around|approximately)\s+)?"
    r"(\d+(?:\.\d+)?)\s*\+?\s*(?:\-|to)\s*(\d+(?:\.\d+)?)\s*\+?\s*years?"
    r"|\b(\d+(?:\.\d+)?)\s*\+?\s*years?(?:\s+of)?\s+(?:experience|exp\.?)\b"
    r"|\b(?:experience|exp\.?)\s*(?:of|:)?\s*(\d+(?:\.\d+)?)\s*\+?\s*years?\b",
    re.I,
)
DATE_RANGE_RE = re.compile(
    r"("
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?|\d{1,2}[/\-])"
    r"[.\s/\-]*(?:19|20)?\d{2}"
    r")"
    r"\s*(?:-|–|—|to)\s*"
    r"("
    r"(?:Present|Current|Now|"
    r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?|\d{1,2}[/\-])"
    r"[.\s/\-]*(?:(?:19|20)?\d{2})?"
    r")",
    re.I,
)

PROGRAMMING_LANGUAGES = {
    "python", "java", "javascript", "typescript", "c", "c++", "c#", "go", "golang",
    "rust", "ruby", "php", "swift", "kotlin", "scala", "r", "matlab", "sql",
    "html", "css", "bash", "shell", "powershell",
}
FRAMEWORKS = {
    "react", "angular", "vue", "vue.js", "next.js", "nuxt", "django", "flask",
    "fastapi", "spring", "spring boot", "express", "node.js", "nodejs", ".net",
    "dotnet", "rails", "laravel", "nestjs", "svelte", "remix", "gin",
}
DATABASES = {
    "postgresql", "postgres", "mysql", "mariadb", "mongodb", "redis", "sqlite",
    "oracle", "dynamodb", "cassandra", "elasticsearch", "neo4j", "mssql",
    "sql server",
}
TOOLS = {
    "git", "github", "gitlab", "docker", "kubernetes", "k8s", "aws", "azure",
    "gcp", "linux", "jenkins", "terraform", "ansible", "jira", "figma",
    "postman", "ci/cd", "nginx", "kafka", "rabbitmq", "spark", "hadoop",
    "airflow", "snowflake", "databricks", "vscode", "linux",
}
SOFT_SKILLS = {
    "communication", "leadership", "teamwork", "problem solving",
    "problem-solving", "collaboration", "time management", "adaptability",
    "critical thinking", "mentoring", "ownership",
}

LOCATION_HINT_RE = re.compile(
    r"\b("
    r"Bengaluru|Bangalore|Hyderabad|Chennai|Mumbai|Pune|Delhi|Noida|Gurgaon|"
    r"Gurugram|Kolkata|Ahmedabad|Jaipur|Remote|India|United States|USA|UK|"
    r"Canada|Germany|Singapore|San Francisco|New York|Seattle|Austin|Boston|"
    r"London|Toronto"
    r")\b",
    re.I,
)


def _dedupe_preserve(items: list[str]) -> list[str]:
    seen: OrderedDict[str, str] = OrderedDict()
    for item in items:
        key = re.sub(r"\s+", " ", item.strip())
        if not key:
            continue
        norm = key.casefold()
        if norm not in seen:
            seen[norm] = key
    return list(seen.values())


def _normalize_section_heading(line: str) -> str | None:
    cleaned = re.sub(r"[:\-–—|]+$", "", line.strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip().casefold()
    if not cleaned or len(cleaned) > 60:
        return None
    for canonical, aliases in SECTION_ALIASES.items():
        if cleaned in aliases:
            return canonical
    # Allow "SKILLS & TOOLS" style headings that start with a known alias
    for canonical, aliases in SECTION_ALIASES.items():
        for alias in aliases:
            if cleaned.startswith(alias + " ") or cleaned.startswith(alias + "&"):
                return canonical
    return None


def _split_sections(text: str) -> dict[str, str]:
    lines = [ln.strip() for ln in text.replace("\r", "").split("\n")]
    sections: dict[str, list[str]] = {"_preamble": []}
    current = "_preamble"
    for line in lines:
        if not line:
            sections.setdefault(current, []).append("")
            continue
        heading = _normalize_section_heading(line)
        if heading:
            current = heading
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {
        key: "\n".join(vals).strip()
        for key, vals in sections.items()
        if any(v.strip() for v in vals)
    }


def _snippet(text: str, match: re.Match[str] | None = None, limit: int = 160) -> str:
    if match is not None:
        start = max(0, match.start() - 40)
        end = min(len(text), match.end() + 40)
        return re.sub(r"\s+", " ", text[start:end]).strip()[:limit]
    return re.sub(r"\s+", " ", text).strip()[:limit]


def _extract_name(preamble: str, full_text: str) -> tuple[str | None, str | None]:
    for line in preamble.split("\n")[:8]:
        candidate = line.strip()
        if not candidate or len(candidate) > 80:
            continue
        if EMAIL_RE.search(candidate) or PHONE_RE.search(candidate):
            continue
        if URL_RE.search(candidate):
            continue
        if _normalize_section_heading(candidate):
            continue
        # Prefer 2–4 title-case / alphabetic tokens
        tokens = [t for t in re.split(r"\s+", candidate) if t]
        if 1 < len(tokens) <= 5 and all(re.match(r"^[A-Za-z][A-Za-z.'\-]*$", t) for t in tokens):
            return candidate, candidate
        if len(tokens) == 1 and tokens[0].isalpha() and tokens[0][0].isupper():
            return candidate, candidate
    # Fallback: first line of document
    first = full_text.strip().split("\n", 1)[0].strip()
    if first and not EMAIL_RE.search(first) and len(first) <= 80:
        tokens = first.split()
        if 1 < len(tokens) <= 5 and all(re.match(r"^[A-Za-z][A-Za-z.'\-]*$", t) for t in tokens):
            return first, first
    return None, None


def _extract_location(text: str) -> tuple[str | None, str | None]:
    m = LOCATION_HINT_RE.search(text[:800])
    if not m:
        return None, None
    # Expand to nearby city, state style if present on same line
    line = text[max(0, m.start() - 30) : m.end() + 40]
    line = line.split("\n")[0]
    city_line = re.sub(r"[|•·].*$", "", line)
    city_line = re.sub(r"\s+", " ", city_line).strip(" ,-|")
    # Prefer the matched city token if the line is noisy
    if len(city_line) > 60:
        return m.group(1), _snippet(text, m)
    return city_line or m.group(1), _snippet(text, m)


def _classify_skill(token: str) -> str:
    key = token.strip().casefold()
    key = key.replace("js", "js")  # keep
    if key in PROGRAMMING_LANGUAGES or key.rstrip(".") in PROGRAMMING_LANGUAGES:
        return "programming_languages"
    if key in FRAMEWORKS:
        return "frameworks"
    if key in DATABASES:
        return "databases"
    if key in TOOLS:
        return "tools_and_platforms"
    if key in SOFT_SKILLS:
        return "soft_skills"
    return "technical_skills"


def _parse_skills(section: str) -> tuple[SkillsBucket, str | None]:
    if not section:
        return SkillsBucket(), None
    # Split on common delimiters while keeping multi-word skills
    raw_parts = re.split(r"[\n,|/•·;]+", section)
    labeled: dict[str, list[str]] = {
        "technical_skills": [],
        "programming_languages": [],
        "frameworks": [],
        "databases": [],
        "tools_and_platforms": [],
        "soft_skills": [],
    }
    for part in raw_parts:
        item = part.strip(" -\t")
        if not item or len(item) > 60:
            continue
        # "Languages: Python, Java"
        label_match = re.match(
            r"^(languages?|frameworks?|databases?|tools?(?:\s*(?:&|and)\s*platforms?)?"
            r"|platforms?|soft\s*skills?|technical(?:\s*skills?)?)\s*[:\-]\s*(.+)$",
            item,
            re.I,
        )
        if label_match:
            label = label_match.group(1).casefold()
            rest = label_match.group(2)
            bucket = "technical_skills"
            if "language" in label:
                bucket = "programming_languages"
            elif "framework" in label:
                bucket = "frameworks"
            elif "database" in label:
                bucket = "databases"
            elif "tool" in label or "platform" in label:
                bucket = "tools_and_platforms"
            elif "soft" in label:
                bucket = "soft_skills"
            for sub in re.split(r"[,|/]+", rest):
                skill = sub.strip()
                if skill:
                    labeled[bucket].append(skill)
            continue
        labeled[_classify_skill(item)].append(item)

    skills = SkillsBucket(
        technical_skills=_dedupe_preserve(labeled["technical_skills"]),
        programming_languages=_dedupe_preserve(labeled["programming_languages"]),
        frameworks=_dedupe_preserve(labeled["frameworks"]),
        databases=_dedupe_preserve(labeled["databases"]),
        tools_and_platforms=_dedupe_preserve(labeled["tools_and_platforms"]),
        soft_skills=_dedupe_preserve(labeled["soft_skills"]),
    )
    evidence = _snippet(section) if any(
        [
            skills.technical_skills,
            skills.programming_languages,
            skills.frameworks,
            skills.databases,
            skills.tools_and_platforms,
            skills.soft_skills,
        ]
    ) else None
    return skills, evidence


def _parse_education(section: str) -> list[EducationEntry]:
    if not section:
        return []
    blocks = re.split(r"\n\s*\n+", section)
    if len(blocks) == 1:
        # Fallback: split on degree lines
        lines = [ln for ln in section.split("\n") if ln.strip()]
        blocks = []
        current: list[str] = []
        for ln in lines:
            if DEGREE_RE.search(ln) and current:
                blocks.append("\n".join(current))
                current = [ln]
            else:
                current.append(ln)
        if current:
            blocks.append("\n".join(current))

    entries: list[EducationEntry] = []
    for block in blocks:
        text = block.strip()
        if not text:
            continue
        degree_m = DEGREE_RE.search(text)
        year_m = YEAR_RE.search(text)
        marks_m = MARKS_RE.search(text)
        institution = None
        field = None
        lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
        for ln in lines:
            if DEGREE_RE.search(ln):
                # "B.Tech in Computer Science — IIT Bombay"
                field_m = re.search(
                    r"(?:in|of)\s+([A-Za-z][A-Za-z &/]+?)(?:\s+[—\-–@,]|\s+from\s+|$)",
                    ln,
                    re.I,
                )
                if field_m:
                    field = field_m.group(1).strip()
                inst_m = re.search(
                    r"(?:from|@|—|-|–|,)\s*([A-Za-z][A-Za-z0-9 .,&'\-]{2,80})$",
                    ln,
                )
                if inst_m and not DEGREE_RE.fullmatch(inst_m.group(1).strip()):
                    institution = inst_m.group(1).strip(" ,")
            elif not institution and not DEGREE_RE.search(ln) and not MARKS_RE.search(ln):
                if not YEAR_RE.fullmatch(ln.strip()):
                    institution = ln.strip(" ,-|")
        if not degree_m and not institution:
            continue
        entries.append(
            EducationEntry(
                degree=degree_m.group(1) if degree_m else None,
                institution=institution,
                field_of_study=field,
                graduation_year=year_m.group(1) if year_m else None,
                marks=marks_m.group(1) if marks_m else None,
                evidence=_snippet(text),
            )
        )
    return entries


def _parse_employment(section: str) -> list[EmploymentEntry]:
    if not section:
        return []
    blocks = re.split(r"\n\s*\n+", section.strip())
    entries: list[EmploymentEntry] = []
    for block in blocks:
        text = block.strip()
        if not text:
            continue
        lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
        if not lines:
            continue
        header = lines[0]
        date_m = DATE_RANGE_RE.search(text)
        company = None
        title = None

        # Patterns: "Software Engineer — Acme Corp" or "Acme Corp | Software Engineer"
        if "—" in header or " - " in header or "–" in header:
            parts = re.split(r"\s*[—–\-]\s*", header, maxsplit=1)
            if len(parts) == 2:
                left, right = parts[0].strip(), parts[1].strip()
                # Prefer shorter left as title when it looks like a title
                if date_m and DATE_RANGE_RE.search(right):
                    title = left
                else:
                    title, company = left, right
        elif "|" in header:
            parts = [p.strip() for p in header.split("|")]
            if len(parts) >= 2:
                # Heuristic: company often second when first looks like title
                title, company = parts[0], parts[1]
        else:
            title = header

        responsibilities = []
        for ln in lines[1:]:
            if DATE_RANGE_RE.fullmatch(ln):
                continue
            bullet = re.sub(r"^[\-•·*]+\s*", "", ln).strip()
            if bullet and bullet != header:
                responsibilities.append(bullet)

        if not title and not company and not responsibilities:
            continue
        entries.append(
            EmploymentEntry(
                job_title=title,
                company=company,
                start_date=date_m.group(1).strip() if date_m else None,
                end_date=date_m.group(2).strip() if date_m else None,
                responsibilities=responsibilities,
                evidence=_snippet(text),
            )
        )
    return entries


def _parse_projects(section: str) -> list[ProjectEntry]:
    if not section:
        return []
    blocks = re.split(r"\n\s*\n+", section.strip())
    entries: list[ProjectEntry] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        name = re.sub(r"^[\-•·*]+\s*", "", lines[0])
        desc_parts = []
        techs: list[str] = []
        for ln in lines[1:]:
            tech_m = re.match(
                r"(?:tech(?:nologies)?|stack|built with)\s*[:\-]\s*(.+)$",
                ln,
                re.I,
            )
            if tech_m:
                techs.extend(
                    t.strip() for t in re.split(r"[,|/]", tech_m.group(1)) if t.strip()
                )
            else:
                desc_parts.append(re.sub(r"^[\-•·*]+\s*", "", ln))
        entries.append(
            ProjectEntry(
                name=name[:200] if name else None,
                description=" ".join(desc_parts) if desc_parts else None,
                technologies=_dedupe_preserve(techs),
                evidence=_snippet(block),
            )
        )
    return entries


def _parse_certifications(section: str) -> list[CertificationEntry]:
    if not section:
        return []
    entries: list[CertificationEntry] = []
    for ln in section.split("\n"):
        line = re.sub(r"^[\-•·*]+\s*", "", ln.strip())
        if not line:
            continue
        year_m = YEAR_RE.search(line)
        org = None
        name = line
        if "—" in line or " - " in line or "–" in line:
            parts = re.split(r"\s*[—–\-]\s*", line, maxsplit=1)
            if len(parts) == 2:
                name, org = parts[0].strip(), parts[1].strip()
                org = re.sub(r"\b(19|20)\d{2}\b", "", org).strip(" ,-|")
        elif "|" in line:
            parts = [p.strip() for p in line.split("|", 1)]
            name, org = parts[0], parts[1] if len(parts) > 1 else None
        entries.append(
            CertificationEntry(
                name=name[:300] if name else None,
                issuing_organization=org or None,
                date=year_m.group(1) if year_m else None,
                evidence=_snippet(line),
            )
        )
    return entries


def _portfolio_url(urls: list[str], linkedin: str | None, github: str | None) -> str | None:
    skip = set()
    if linkedin:
        skip.add(linkedin.rstrip("/").casefold())
    if github:
        skip.add(github.rstrip("/").casefold())
    for url in urls:
        key = url.rstrip("/").casefold()
        if key in skip:
            continue
        if "linkedin.com" in key or "github.com" in key:
            continue
        return url
    return None


def extract_profile(text: str) -> CandidateProfileData:
    """Parse resume text into a structured CandidateProfileData."""
    if not text or not text.strip():
        return CandidateProfileData()

    sections = _split_sections(text)
    preamble = sections.get("_preamble", "")
    evidence: dict[str, str] = {}

    email_m = EMAIL_RE.search(text)
    email = email_m.group(1) if email_m else None
    if email:
        evidence["email"] = _snippet(text, email_m)

    phone_m = PHONE_RE.search(text)
    phone = None
    if phone_m:
        phone = re.sub(r"\s+", " ", phone_m.group(0)).strip()
        evidence["phone"] = _snippet(text, phone_m)

    linkedin_m = LINKEDIN_RE.search(text)
    linkedin = linkedin_m.group(1).rstrip("/") if linkedin_m else None
    if linkedin:
        evidence["linkedin_url"] = linkedin

    github_m = GITHUB_RE.search(text)
    github = github_m.group(1).rstrip("/") if github_m else None
    if github:
        evidence["github_url"] = github

    all_urls = [m.group(1).rstrip(".,);") for m in URL_RE.finditer(text)]
    portfolio = _portfolio_url(all_urls, linkedin, github)
    if portfolio:
        evidence["portfolio_url"] = portfolio

    full_name, name_ev = _extract_name(preamble, text)
    if full_name and name_ev:
        evidence["full_name"] = name_ev

    location, loc_ev = _extract_location(preamble or text[:600])
    if location and loc_ev:
        evidence["location"] = loc_ev

    summary = sections.get("summary") or None
    if summary:
        evidence["professional_summary"] = _snippet(summary, limit=240)

    # Experience years only from explicit statements — never invent from dates
    total_years: float | None = None
    years_m = EXPERIENCE_YEARS_RE.search(text)
    if years_m:
        g = years_m.groups()
        if g[0] and g[1]:
            # Range like 3-5 years — use the upper bound only if phrased as total?
            # Spec: only when supported; for ranges take the first number as stated total
            # Prefer single number forms; for ranges store None unless "X+ years"
            total_years = None
        elif g[2]:
            total_years = float(g[2])
        elif g[3]:
            total_years = float(g[3])
        if total_years is not None:
            evidence["total_experience_years"] = _snippet(text, years_m)
        elif g[0] and g[1]:
            # Explicit range with "years" — keep as None (ambiguous total)
            pass
        else:
            # Also handle "3+ years" captured in group 2/3
            pass

    # Re-check single-value patterns more carefully
    single_years = re.search(
        r"\b(\d+(?:\.\d+)?)\s*\+?\s*years?(?:\s+of)?\s+(?:experience|exp\.?)\b"
        r"|\b(?:experience|exp\.?)\s*(?:of|:)?\s*(\d+(?:\.\d+)?)\s*\+?\s*years?\b",
        text,
        re.I,
    )
    if single_years:
        total_years = float(single_years.group(1) or single_years.group(2))
        evidence["total_experience_years"] = _snippet(text, single_years)

    employment = _parse_employment(sections.get("experience", ""))
    previous_titles: list[str] = []
    companies: list[str] = []
    current_title = None
    for i, entry in enumerate(employment):
        if entry.job_title:
            if i == 0:
                current_title = entry.job_title
            else:
                previous_titles.append(entry.job_title)
        if entry.company:
            companies.append(entry.company)
    previous_titles = _dedupe_preserve(previous_titles)
    companies = _dedupe_preserve(companies)
    if employment:
        evidence["employment_history"] = _snippet(sections.get("experience", ""))

    skills, skills_ev = _parse_skills(sections.get("skills", ""))
    if skills_ev:
        evidence["skills"] = skills_ev

    education = _parse_education(sections.get("education", ""))
    if education:
        evidence["education"] = _snippet(sections.get("education", ""))

    projects = _parse_projects(sections.get("projects", ""))
    if projects:
        evidence["projects"] = _snippet(sections.get("projects", ""))

    certifications = _parse_certifications(sections.get("certifications", ""))
    if certifications:
        evidence["certifications"] = _snippet(sections.get("certifications", ""))

    return CandidateProfileData(
        full_name=full_name,
        email=email,
        phone=phone,
        location=location,
        linkedin_url=linkedin,
        github_url=github,
        portfolio_url=portfolio,
        professional_summary=summary,
        total_experience_years=total_years,
        current_job_title=current_title,
        previous_job_titles=previous_titles,
        companies=companies,
        employment_history=employment,
        skills=skills,
        education=education,
        projects=projects,
        certifications=certifications,
        evidence=evidence,
    )
