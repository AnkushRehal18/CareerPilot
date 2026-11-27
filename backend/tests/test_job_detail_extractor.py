"""Unit tests for generic job detail extraction (no network)."""

from app.services.job_detail_extractor import extract_job_details


SAMPLE_HTML = """
<html>
<head>
  <meta name="description" content="Short meta description that should lose to JSON-LD." />
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    "title": "Data Analyst",
    "description": "<p>Build dashboards with <b>Python</b> and SQL. 3-5 years experience. Bachelor's degree required.</p>",
    "employmentType": "FULL_TIME",
    "jobLocationType": "TELECOMMUTE",
    "baseSalary": {
      "currency": "INR",
      "value": {"minValue": 500000, "maxValue": 900000, "unitText": "YEAR"}
    },
    "skills": ["Python", "SQL", "Tableau"],
    "educationRequirements": "Bachelor's degree",
    "experienceRequirements": "3-5 years",
    "url": "https://example.com/jobs/123/apply"
  }
  </script>
</head>
<body>
  <a href="/careers/apply-now">Apply Now</a>
  <div class="job-description">Fallback HTML description.</div>
</body>
</html>
"""


def test_json_ld_extraction():
    details = extract_job_details(SAMPLE_HTML, "https://example.com/jobs/123")
    assert details.description and "Build dashboards" in details.description
    assert details.apply_url == "https://example.com/jobs/123/apply"
    assert details.salary_min == 500000
    assert details.salary_max == 900000
    assert details.salary_currency == "INR"
    assert details.employment_type == "fulltime"
    assert details.workplace_type == "remote"
    assert details.skills and "Python" in details.skills
    assert details.education and "Bachelor" in details.education
    assert details.experience_min == 3.0
    assert details.experience_max == 5.0
    assert "json-ld" in details.extraction_sources


def test_experience_parsed_from_json_ld_description_when_field_missing():
    html = """
    <html><head><script type="application/ld+json">
    {"@type":"JobPosting","description":"<p>Role needs 2-4 years experience with Python.</p>"}
    </script></head><body></body></html>
    """
    details = extract_job_details(html, "https://example.com/job")
    assert details.experience_min == 2.0
    assert details.experience_max == 4.0


def test_html_fallback_when_no_json_ld():
    html = """
    <html><body>
      <div id="jobDescriptionText">
        We need a hybrid Data Analyst with Excel and Power BI.
        Full-time role. At least 2 years experience. Master's degree preferred.
      </div>
      <a href="https://company.example/apply/42">Apply for this job</a>
    </body></html>
    """
    details = extract_job_details(html, "https://company.example/job/42")
    assert details.description and "Data Analyst" in details.description
    assert details.apply_url == "https://company.example/apply/42"
    assert details.workplace_type == "hybrid"
    assert details.employment_type == "fulltime"
    assert details.experience_min == 2.0
    assert details.skills and "Excel" in details.skills
    assert "html" in details.extraction_sources
