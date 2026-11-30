import type {
  CandidateProfile,
  CertificationEntry,
  EducationEntry,
  EmploymentEntry,
  ProjectEntry,
  SkillsBucket,
} from "@/types/api";

export function emptySkills(): SkillsBucket {
  return {
    technical_skills: [],
    programming_languages: [],
    frameworks: [],
    databases: [],
    tools_and_platforms: [],
    soft_skills: [],
  };
}

export function emptyEmployment(): EmploymentEntry {
  return {
    job_title: null,
    company: null,
    start_date: null,
    end_date: null,
    responsibilities: [],
    evidence: null,
  };
}

export function emptyEducation(): EducationEntry {
  return {
    degree: null,
    institution: null,
    field_of_study: null,
    graduation_year: null,
    marks: null,
    evidence: null,
  };
}

export function emptyProject(): ProjectEntry {
  return {
    name: null,
    description: null,
    technologies: [],
    evidence: null,
  };
}

export function emptyCertification(): CertificationEntry {
  return {
    name: null,
    issuing_organization: null,
    date: null,
    evidence: null,
  };
}

export function profileToFormState(
  profile: CandidateProfile,
): Omit<CandidateProfile, "id" | "resume_id" | "created_at" | "updated_at"> {
  return {
    full_name: profile.full_name,
    email: profile.email,
    phone: profile.phone,
    location: profile.location,
    linkedin_url: profile.linkedin_url,
    github_url: profile.github_url,
    portfolio_url: profile.portfolio_url,
    professional_summary: profile.professional_summary,
    total_experience_years: profile.total_experience_years,
    current_job_title: profile.current_job_title,
    previous_job_titles: [...(profile.previous_job_titles ?? [])],
    companies: [...(profile.companies ?? [])],
    employment_history: (profile.employment_history ?? []).map((entry) => ({
      ...entry,
      responsibilities: [...(entry.responsibilities ?? [])],
    })),
    skills: {
      ...emptySkills(),
      ...(profile.skills ?? {}),
      technical_skills: [...(profile.skills?.technical_skills ?? [])],
      programming_languages: [...(profile.skills?.programming_languages ?? [])],
      frameworks: [...(profile.skills?.frameworks ?? [])],
      databases: [...(profile.skills?.databases ?? [])],
      tools_and_platforms: [...(profile.skills?.tools_and_platforms ?? [])],
      soft_skills: [...(profile.skills?.soft_skills ?? [])],
    },
    education: (profile.education ?? []).map((entry) => ({ ...entry })),
    projects: (profile.projects ?? []).map((entry) => ({
      ...entry,
      technologies: [...(entry.technologies ?? [])],
    })),
    certifications: (profile.certifications ?? []).map((entry) => ({
      ...entry,
    })),
    evidence: { ...(profile.evidence ?? {}) },
  };
}

/** Non-percentage completion cues for dashboard — only facts we can define clearly. */
export function describeProfileCoverage(profile: CandidateProfile): {
  present: string[];
  missing: string[];
} {
  const present: string[] = [];
  const missing: string[] = [];

  const checks: Array<[string, boolean]> = [
    ["Full name", Boolean(profile.full_name?.trim())],
    ["Email", Boolean(profile.email?.trim())],
    ["Phone", Boolean(profile.phone?.trim())],
    ["Location", Boolean(profile.location?.trim())],
    ["Summary", Boolean(profile.professional_summary?.trim())],
    [
      "Skills",
      Object.values(profile.skills ?? {}).some(
        (list) => Array.isArray(list) && list.length > 0,
      ),
    ],
    ["Work experience", (profile.employment_history ?? []).length > 0],
    ["Education", (profile.education ?? []).length > 0],
    ["Projects", (profile.projects ?? []).length > 0],
    ["Certifications", (profile.certifications ?? []).length > 0],
  ];

  for (const [label, ok] of checks) {
    if (ok) present.push(label);
    else missing.push(label);
  }
  return { present, missing };
}

export function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}
