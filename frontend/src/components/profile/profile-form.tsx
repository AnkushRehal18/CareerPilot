"use client";

import { useState } from "react";
import { Loader2, Plus, Trash2 } from "lucide-react";

import { StringListEditor } from "@/components/profile/string-list-editor";
import { ErrorState } from "@/components/shared/error-state";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useUpdateProfile } from "@/hooks/use-profile";
import {
  emptyCertification,
  emptyEducation,
  emptyEmployment,
  emptyProject,
  profileToFormState,
} from "@/lib/profile-utils";
import type {
  CandidateProfile,
  CandidateProfileUpdate,
  SkillsBucket,
} from "@/types/api";

type FormState = ReturnType<typeof profileToFormState>;

function Field({
  id,
  label,
  value,
  onChange,
  placeholder,
  type = "text",
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  type?: string;
}) {
  const empty = value.trim().length === 0;
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <Label htmlFor={id}>{label}</Label>
        {empty ? (
          <span className="text-[11px] text-muted-foreground">Not set</span>
        ) : null}
      </div>
      <Input
        id={id}
        type={type}
        value={value}
        placeholder={placeholder ?? "—"}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );
}

export function ProfileForm({
  profile,
  showUploadNotice = false,
}: {
  profile: CandidateProfile;
  showUploadNotice?: boolean;
}) {
  const update = useUpdateProfile();
  const [form, setForm] = useState<FormState>(() => profileToFormState(profile));
  const [savedAt, setSavedAt] = useState<string | null>(null);

  function patch<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => ({ ...current, [key]: value }));
    setSavedAt(null);
  }

  function patchSkills(key: keyof SkillsBucket, values: string[]) {
    setForm((current) => ({
      ...current,
      skills: { ...current.skills, [key]: values },
    }));
    setSavedAt(null);
  }

  async function onSave(event: React.FormEvent) {
    event.preventDefault();
    const payload: CandidateProfileUpdate = {
      ...form,
      full_name: form.full_name?.trim() || null,
      email: form.email?.trim() || null,
      phone: form.phone?.trim() || null,
      location: form.location?.trim() || null,
      linkedin_url: form.linkedin_url?.trim() || null,
      github_url: form.github_url?.trim() || null,
      portfolio_url: form.portfolio_url?.trim() || null,
      professional_summary: form.professional_summary?.trim() || null,
      current_job_title: form.current_job_title?.trim() || null,
      total_experience_years:
        form.total_experience_years === null ||
        Number.isNaN(form.total_experience_years)
          ? null
          : form.total_experience_years,
      // Preserve evidence and derived lists from backend unless edited
      evidence: form.evidence,
      previous_job_titles: form.previous_job_titles,
      companies: form.companies,
    };
    await update.mutateAsync(payload);
    setSavedAt(new Date().toLocaleTimeString());
  }

  return (
    <form onSubmit={(event) => void onSave(event)} className="space-y-6">
      {showUploadNotice ? (
        <Alert>
          <AlertTitle>Resume imported</AlertTitle>
          <AlertDescription>
            Review the extracted fields below. Empty values mean the extractor
            could not find them — edit freely, then save.
          </AlertDescription>
        </Alert>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Personal information</CardTitle>
          <CardDescription>Contact details from your resume</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <Field
            id="full_name"
            label="Full name"
            value={form.full_name ?? ""}
            onChange={(value) => patch("full_name", value || null)}
          />
          <Field
            id="email"
            label="Email"
            type="email"
            value={form.email ?? ""}
            onChange={(value) => patch("email", value || null)}
          />
          <Field
            id="phone"
            label="Phone"
            value={form.phone ?? ""}
            onChange={(value) => patch("phone", value || null)}
          />
          <Field
            id="location"
            label="Location"
            value={form.location ?? ""}
            onChange={(value) => patch("location", value || null)}
          />
          <Field
            id="linkedin_url"
            label="LinkedIn"
            value={form.linkedin_url ?? ""}
            onChange={(value) => patch("linkedin_url", value || null)}
          />
          <Field
            id="github_url"
            label="GitHub"
            value={form.github_url ?? ""}
            onChange={(value) => patch("github_url", value || null)}
          />
          <div className="sm:col-span-2">
            <Field
              id="portfolio_url"
              label="Portfolio"
              value={form.portfolio_url ?? ""}
              onChange={(value) => patch("portfolio_url", value || null)}
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Professional summary</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2 sm:col-span-2">
            <div className="flex items-center justify-between">
              <Label htmlFor="professional_summary">Summary</Label>
              {!form.professional_summary?.trim() ? (
                <span className="text-[11px] text-muted-foreground">Not set</span>
              ) : null}
            </div>
            <Textarea
              id="professional_summary"
              rows={4}
              value={form.professional_summary ?? ""}
              onChange={(event) =>
                patch("professional_summary", event.target.value || null)
              }
            />
          </div>
          <Field
            id="current_job_title"
            label="Current / recent job title"
            value={form.current_job_title ?? ""}
            onChange={(value) => patch("current_job_title", value || null)}
          />
          <Field
            id="total_experience_years"
            label="Total experience (years)"
            type="number"
            value={
              form.total_experience_years == null
                ? ""
                : String(form.total_experience_years)
            }
            onChange={(value) => {
              if (!value.trim()) {
                patch("total_experience_years", null);
                return;
              }
              const parsed = Number(value);
              patch(
                "total_experience_years",
                Number.isFinite(parsed) ? parsed : null,
              );
            }}
          />
          <div className="sm:col-span-2">
            <StringListEditor
              id="previous_job_titles"
              label="Previous job titles"
              values={form.previous_job_titles}
              onChange={(values) => patch("previous_job_titles", values)}
            />
          </div>
          <div className="sm:col-span-2">
            <StringListEditor
              id="companies"
              label="Companies"
              values={form.companies}
              onChange={(values) => patch("companies", values)}
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Skills</CardTitle>
          <CardDescription>
            Preserve original names; duplicates are fine to clean up here.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-5 sm:grid-cols-2">
          {(
            [
              ["programming_languages", "Programming languages"],
              ["frameworks", "Frameworks"],
              ["databases", "Databases"],
              ["tools_and_platforms", "Tools and platforms"],
              ["soft_skills", "Soft skills"],
              ["technical_skills", "Other technical skills"],
            ] as const
          ).map(([key, label]) => (
            <StringListEditor
              key={key}
              id={`skills_${key}`}
              label={label}
              values={form.skills[key]}
              onChange={(values) => patchSkills(key, values)}
            />
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-start justify-between space-y-0">
          <div>
            <CardTitle>Work experience</CardTitle>
            <CardDescription>Roles and responsibilities</CardDescription>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() =>
              patch("employment_history", [
                ...form.employment_history,
                emptyEmployment(),
              ])
            }
          >
            <Plus className="size-4" />
            Add role
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          {form.employment_history.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No employment entries yet.
            </p>
          ) : null}
          {form.employment_history.map((entry, index) => (
            <div
              key={`emp-${index}`}
              className="space-y-3 rounded-xl border border-border p-4"
            >
              <div className="flex items-center justify-between">
                <p className="text-sm font-medium">Role {index + 1}</p>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    patch(
                      "employment_history",
                      form.employment_history.filter((_, i) => i !== index),
                    )
                  }
                >
                  <Trash2 className="size-4" />
                  Remove
                </Button>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field
                  id={`emp_title_${index}`}
                  label="Job title"
                  value={entry.job_title ?? ""}
                  onChange={(value) => {
                    const next = [...form.employment_history];
                    next[index] = { ...entry, job_title: value || null };
                    patch("employment_history", next);
                  }}
                />
                <Field
                  id={`emp_company_${index}`}
                  label="Company"
                  value={entry.company ?? ""}
                  onChange={(value) => {
                    const next = [...form.employment_history];
                    next[index] = { ...entry, company: value || null };
                    patch("employment_history", next);
                  }}
                />
                <Field
                  id={`emp_start_${index}`}
                  label="Start date"
                  value={entry.start_date ?? ""}
                  onChange={(value) => {
                    const next = [...form.employment_history];
                    next[index] = { ...entry, start_date: value || null };
                    patch("employment_history", next);
                  }}
                />
                <Field
                  id={`emp_end_${index}`}
                  label="End date"
                  value={entry.end_date ?? ""}
                  onChange={(value) => {
                    const next = [...form.employment_history];
                    next[index] = { ...entry, end_date: value || null };
                    patch("employment_history", next);
                  }}
                />
              </div>
              <StringListEditor
                id={`emp_resp_${index}`}
                label="Responsibilities"
                values={entry.responsibilities ?? []}
                onChange={(values) => {
                  const next = [...form.employment_history];
                  next[index] = { ...entry, responsibilities: values };
                  patch("employment_history", next);
                }}
                placeholder="Add responsibility"
              />
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-start justify-between space-y-0">
          <div>
            <CardTitle>Education</CardTitle>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() =>
              patch("education", [...form.education, emptyEducation()])
            }
          >
            <Plus className="size-4" />
            Add education
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          {form.education.length === 0 ? (
            <p className="text-sm text-muted-foreground">No education entries yet.</p>
          ) : null}
          {form.education.map((entry, index) => (
            <div
              key={`edu-${index}`}
              className="space-y-3 rounded-xl border border-border p-4"
            >
              <div className="flex items-center justify-between">
                <p className="text-sm font-medium">Education {index + 1}</p>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    patch(
                      "education",
                      form.education.filter((_, i) => i !== index),
                    )
                  }
                >
                  <Trash2 className="size-4" />
                  Remove
                </Button>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field
                  id={`edu_degree_${index}`}
                  label="Degree"
                  value={entry.degree ?? ""}
                  onChange={(value) => {
                    const next = [...form.education];
                    next[index] = { ...entry, degree: value || null };
                    patch("education", next);
                  }}
                />
                <Field
                  id={`edu_institution_${index}`}
                  label="Institution"
                  value={entry.institution ?? ""}
                  onChange={(value) => {
                    const next = [...form.education];
                    next[index] = { ...entry, institution: value || null };
                    patch("education", next);
                  }}
                />
                <Field
                  id={`edu_field_${index}`}
                  label="Field of study"
                  value={entry.field_of_study ?? ""}
                  onChange={(value) => {
                    const next = [...form.education];
                    next[index] = { ...entry, field_of_study: value || null };
                    patch("education", next);
                  }}
                />
                <Field
                  id={`edu_year_${index}`}
                  label="Graduation year"
                  value={entry.graduation_year ?? ""}
                  onChange={(value) => {
                    const next = [...form.education];
                    next[index] = { ...entry, graduation_year: value || null };
                    patch("education", next);
                  }}
                />
                <Field
                  id={`edu_marks_${index}`}
                  label="Percentage / CGPA"
                  value={entry.marks ?? ""}
                  onChange={(value) => {
                    const next = [...form.education];
                    next[index] = { ...entry, marks: value || null };
                    patch("education", next);
                  }}
                />
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-start justify-between space-y-0">
          <div>
            <CardTitle>Projects</CardTitle>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() =>
              patch("projects", [...form.projects, emptyProject()])
            }
          >
            <Plus className="size-4" />
            Add project
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          {form.projects.length === 0 ? (
            <p className="text-sm text-muted-foreground">No projects yet.</p>
          ) : null}
          {form.projects.map((entry, index) => (
            <div
              key={`proj-${index}`}
              className="space-y-3 rounded-xl border border-border p-4"
            >
              <div className="flex items-center justify-between">
                <p className="text-sm font-medium">Project {index + 1}</p>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    patch(
                      "projects",
                      form.projects.filter((_, i) => i !== index),
                    )
                  }
                >
                  <Trash2 className="size-4" />
                  Remove
                </Button>
              </div>
              <Field
                id={`proj_name_${index}`}
                label="Project name"
                value={entry.name ?? ""}
                onChange={(value) => {
                  const next = [...form.projects];
                  next[index] = { ...entry, name: value || null };
                  patch("projects", next);
                }}
              />
              <div className="space-y-2">
                <Label htmlFor={`proj_desc_${index}`}>Description</Label>
                <Textarea
                  id={`proj_desc_${index}`}
                  rows={3}
                  value={entry.description ?? ""}
                  onChange={(event) => {
                    const next = [...form.projects];
                    next[index] = {
                      ...entry,
                      description: event.target.value || null,
                    };
                    patch("projects", next);
                  }}
                />
              </div>
              <StringListEditor
                id={`proj_tech_${index}`}
                label="Technologies"
                values={entry.technologies ?? []}
                onChange={(values) => {
                  const next = [...form.projects];
                  next[index] = { ...entry, technologies: values };
                  patch("projects", next);
                }}
              />
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-start justify-between space-y-0">
          <div>
            <CardTitle>Certifications</CardTitle>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() =>
              patch("certifications", [
                ...form.certifications,
                emptyCertification(),
              ])
            }
          >
            <Plus className="size-4" />
            Add certification
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          {form.certifications.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No certifications yet.
            </p>
          ) : null}
          {form.certifications.map((entry, index) => (
            <div
              key={`cert-${index}`}
              className="space-y-3 rounded-xl border border-border p-4"
            >
              <div className="flex items-center justify-between">
                <p className="text-sm font-medium">Certification {index + 1}</p>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    patch(
                      "certifications",
                      form.certifications.filter((_, i) => i !== index),
                    )
                  }
                >
                  <Trash2 className="size-4" />
                  Remove
                </Button>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field
                  id={`cert_name_${index}`}
                  label="Name"
                  value={entry.name ?? ""}
                  onChange={(value) => {
                    const next = [...form.certifications];
                    next[index] = { ...entry, name: value || null };
                    patch("certifications", next);
                  }}
                />
                <Field
                  id={`cert_org_${index}`}
                  label="Issuing organization"
                  value={entry.issuing_organization ?? ""}
                  onChange={(value) => {
                    const next = [...form.certifications];
                    next[index] = {
                      ...entry,
                      issuing_organization: value || null,
                    };
                    patch("certifications", next);
                  }}
                />
                <Field
                  id={`cert_date_${index}`}
                  label="Date"
                  value={entry.date ?? ""}
                  onChange={(value) => {
                    const next = [...form.certifications];
                    next[index] = { ...entry, date: value || null };
                    patch("certifications", next);
                  }}
                />
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      {update.isError ? (
        <ErrorState error={update.error} title="Could not save profile" />
      ) : null}
      {update.isSuccess && savedAt ? (
        <Alert>
          <AlertTitle>Saved</AlertTitle>
          <AlertDescription>
            Profile changes were saved at {savedAt}.
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="sticky bottom-0 z-10 flex flex-wrap items-center gap-3 border-t border-border bg-background/95 py-3 backdrop-blur">
        <Button type="submit" disabled={update.isPending} size="lg">
          {update.isPending ? (
            <>
              <Loader2 className="size-4 animate-spin" />
              Saving…
            </>
          ) : (
            "Save changes"
          )}
        </Button>
        <p className="text-xs text-muted-foreground">
          Saves to the local CareerPilot profile (not user-isolated yet).
        </p>
      </div>
    </form>
  );
}
