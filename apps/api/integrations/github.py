import base64
import json
import re
from collections import Counter
from typing import Any

import httpx

from core.llm_router import llm_router

DEFAULT_PYTHON_BACKEND_MUST_HAVES = [
    "python",
    "web framework (fastapi/django/flask)",
    "sql",
    "rest api",
    "git",
]
DEFAULT_PYTHON_BACKEND_NICE_TO_HAVES = ["docker", "testing", "ci/cd", "cloud", "redis", "asyncio"]

SKILL_SYNONYMS: dict[str, tuple[str, ...]] = {
    "python": ("python",),
    "web framework (fastapi/django/flask)": ("fastapi", "django", "flask", "starlette"),
    "fastapi": ("fastapi", "django", "flask", "starlette"),
    "sql": ("sql", "sqlite", "postgres", "postgresql", "sqlalchemy", "mysql", "duckdb"),
    "rest api": ("rest", "api", "fastapi", "django", "flask", "openapi", "uvicorn", "httpx"),
    "docker": ("docker", "dockerfile", "docker-compose", "container"),
    "testing": ("pytest", "unittest", "coverage"),
    "git": ("git", ".github", "workflow"),
    "cloud": ("aws", "gcp", "azure", "vercel", "render", "docker", "s3", "r2"),
    "redis": ("redis", "upstash"),
    "ci/cd": ("github/workflows", "ci", "cd", "actions"),
    "asyncio": ("asyncio", "async", "aiohttp", "uvicorn"),
}

FRAMEWORK_SKILLS = {"web framework (fastapi/django/flask)", "fastapi", "django", "flask"}


async def _fetch_repo_dependency_signals(
    client: httpx.AsyncClient,
    owner: str,
    repo_name: str,
) -> dict[str, str]:
    """Read requirements.txt, pyproject.toml, package.json, Dockerfile, or README."""
    files: dict[str, str] = {}
    for fname in ("requirements.txt", "pyproject.toml", "package.json", "Dockerfile", "README.md"):
        try:
            resp = await client.get(f"https://api.github.com/repos/{owner}/{repo_name}/contents/{fname}")
            if resp.status_code != 200:
                continue
            data = resp.json()
            raw_b64 = data.get("content", "")
            if not raw_b64:
                continue
            files[fname] = base64.b64decode(raw_b64).decode("utf-8", errors="ignore")[:4000].lower()
        except Exception:
            continue
    return files


async def fetch_github_profile(token: str | None = None, username: str | None = None) -> dict[str, Any]:
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
        if token and not username:
            user_resp = await client.get("https://api.github.com/user")
            user_resp.raise_for_status()
            username = user_resp.json()["login"]
        elif username:
            user_resp = await client.get(f"https://api.github.com/users/{username}")
            user_resp.raise_for_status()
        else:
            return {"username": None, "skills": [], "repos": []}

        repos_resp = await client.get(
            f"https://api.github.com/users/{username}/repos",
            params={"sort": "updated", "per_page": 15},
        )
        repos_resp.raise_for_status()
        repos = repos_resp.json()

        lang_counts: Counter[str] = Counter()
        topics: Counter[str] = Counter()
        repo_summaries = []
        for idx, r in enumerate(repos):
            if r.get("language"):
                lang_counts[r["language"]] += 1
            for t in r.get("topics", []):
                topics[t] += 1
            dep_files: dict[str, str] = {}
            # Inspect dependency files for top 6 most recently updated repos
            if idx < 6 and r.get("name"):
                dep_files = await _fetch_repo_dependency_signals(client, username, r["name"])
            repo_summaries.append(
                {
                    "name": r.get("name"),
                    "url": r.get("html_url"),
                    "language": r.get("language"),
                    "stars": r.get("stargazers_count", 0),
                    "description": r.get("description") or "",
                    "topics": r.get("topics", []),
                    "dep_files": dep_files,
                    "dep_text": "\n".join(f"{k}:{v}" for k, v in dep_files.items()),
                }
            )

    skills = [k for k, _ in lang_counts.most_common(12)] + [k for k, _ in topics.most_common(12)]
    return {
        "username": username,
        "skills": list(dict.fromkeys(skills)),
        "languages": dict(lang_counts),
        "repos": repo_summaries,
    }


async def extract_role_requirements(job_text: str) -> dict[str, Any]:
    """Extract must_have and nice_to_have skills via Gemini, or use default Python backend role if no JD given."""
    text = (job_text or "").strip()
    has_explicit_jd = len(text) >= 120 or any(k in text.lower() for k in ("responsibilities", "requirements:", "qualifications", "must have"))
    if has_explicit_jd:
        res = await llm_router.generate(
            f'Extract role skill requirements from: "{text}". '
            'Return strict JSON: {"must_have": ["skill1", ...], "nice_to_have": ["skill2", ...]}. '
            "Keep skills lowercase and concise (e.g. python, fastapi, sql, rest api, docker, testing, git).",
            task="deep",
            json_mode=True,
        )
        try:
            parsed = json.loads(res.text)
            must = [s.strip().lower() for s in parsed.get("must_have", []) if s.strip()]
            nice = [s.strip().lower() for s in parsed.get("nice_to_have", []) if s.strip()]
            if len(must) >= 3:
                return {"must_have": must[:10], "nice_to_have": nice[:6], "used_default": False}
        except Exception:
            pass

    return {
        "must_have": list(DEFAULT_PYTHON_BACKEND_MUST_HAVES),
        "nice_to_have": list(DEFAULT_PYTHON_BACKEND_NICE_TO_HAVES),
        "used_default": True,
    }


def _repo_evidences_skill(repo: dict[str, Any], skill: str) -> tuple[bool, bool, str | None]:
    """
    Returns (strong_match, partial_match, proof_source).
    Frameworks are ONLY counted when found in dependency files, never just repo names.
    """
    syns = SKILL_SYNONYMS.get(skill.lower(), (skill.lower(),))
    lang = (repo.get("language") or "").lower()
    dep_files: dict[str, str] = repo.get("dep_files") or {}
    dep_text = (repo.get("dep_text") or "").lower()
    meta_text = f"{repo.get('name', '')} {repo.get('description', '')} {' '.join(repo.get('topics', []))}".lower()

    for fname in ("requirements.txt", "pyproject.toml", "package.json", "Dockerfile"):
        content = (dep_files.get(fname) or "").lower()
        if not content and f"{fname.lower()}:" in dep_text:
            content = dep_text
        if content:
            for s in syns:
                if s in content:
                    return True, False, fname

    if skill.lower() not in FRAMEWORK_SKILLS:
        for s in syns:
            if s == lang:
                return True, False, f"language:{lang}"
        readme = (dep_files.get("README.md") or "").lower()
        for s in syns:
            if s in readme:
                return False, True, "README.md"
            if s in meta_text:
                return False, True, "topics/description"
    return False, False, None


def match_job_to_profile(
    job_text: str,
    profile: dict[str, Any],
    *,
    requirements: dict[str, Any] | None = None,
) -> dict[str, Any]:
    repos = profile.get("repos", [])
    if requirements is None:
        requirements = {
            "must_have": list(DEFAULT_PYTHON_BACKEND_MUST_HAVES),
            "nice_to_have": list(DEFAULT_PYTHON_BACKEND_NICE_TO_HAVES),
            "used_default": True,
        }

    must_haves: list[str] = requirements.get("must_have", list(DEFAULT_PYTHON_BACKEND_MUST_HAVES))
    nice_to_haves: list[str] = requirements.get("nice_to_have", [])

    matched: list[dict[str, Any]] = []
    partial: list[dict[str, Any]] = []
    missing: list[str] = []

    must_matched_count = 0
    nice_matched_count = 0
    total_weight = 0.0
    earned_weight = 0.0

    for req_list, weight, is_must in ((must_haves, 2.0, True), (nice_to_haves, 1.0, False)):
        for skill in req_list:
            total_weight += weight
            strong_repos: list[str] = []
            proof_details: list[str] = []
            partial_repos: list[str] = []
            for r in repos:
                strong, part, src = _repo_evidences_skill(r, skill)
                if strong and r.get("name"):
                    strong_repos.append(r["name"])
                    proof_details.append(f"{r['name']} ({src})")
                elif part and r.get("name"):
                    partial_repos.append(r["name"])

            if strong_repos:
                earned_weight += weight
                if is_must:
                    must_matched_count += 1
                else:
                    nice_matched_count += 1
                matched.append({
                    "skill": skill,
                    "proof_repos": strong_repos[:3],
                    "proof_details": proof_details[:3],
                    "tier": "must_have" if is_must else "nice_to_have",
                })
            elif partial_repos:
                earned_weight += weight * 0.5
                partial.append({"skill": skill, "proof_repos": partial_repos[:3], "tier": "must_have" if is_must else "nice_to_have"})
            else:
                missing.append(skill)

    raw_score = int(round((earned_weight / max(total_weight, 1.0)) * 100))
    if must_matched_count < len(must_haves) and raw_score >= 100:
        raw_score = 95

    must_score = int(round((must_matched_count / max(len(must_haves), 1)) * 100))
    nice_score = int(round((nice_matched_count / max(len(nice_to_haves), 1)) * 100)) if nice_to_haves else 0
    formula = f"{must_matched_count} of {len(must_haves)} must-haves"
    return {
        "fit_score": raw_score,
        "must_have_score": must_score,
        "nice_to_have_score": nice_score,
        "formula": formula,
        "must_have_matched": must_matched_count,
        "must_have_total": len(must_haves),
        "nice_to_have_matched": nice_matched_count,
        "nice_to_have_total": len(nice_to_haves),
        "used_default_role": bool(requirements.get("used_default")),
        "matched": matched,
        "partial": partial,
        "missing": missing,
        "username": profile.get("username"),
    }


async def check_latest_release(repo_slug: str) -> dict[str, Any]:
    """Fetch latest GitHub release tag for owner/repo."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(f"https://api.github.com/repos/{repo_slug}/releases/latest")
        if resp.status_code == 404:
            return {"repo": repo_slug, "tag": None}
        resp.raise_for_status()
        data = resp.json()
        return {
            "repo": repo_slug,
            "tag": data.get("tag_name"),
            "name": data.get("name"),
            "url": data.get("html_url"),
            "published_at": data.get("published_at"),
        }
