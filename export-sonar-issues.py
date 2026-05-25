import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests


def sonar_get(
    base_url: str,
    token: str,
    endpoint: str,
    params: Dict[str, Any],
    auth_mode: str = "bearer",
) -> Dict[str, Any]:
    """
    Calls SonarQube Web API.

    auth_mode:
      bearer -> Authorization: Bearer <token>
      basic  -> token as username, blank password
    """

    url = f"{base_url.rstrip('/')}{endpoint}"

    if auth_mode == "bearer":
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(url, headers=headers, params=params, timeout=60)
    else:
        response = requests.get(url, auth=(token, ""), params=params, timeout=60)

    if response.status_code == 401:
        raise RuntimeError(
            "Unauthorized. Check your token, permissions, or try --auth-mode basic."
        )

    if response.status_code == 403:
        raise RuntimeError(
            "Forbidden. Your token does not have permission to read this project."
        )

    if not response.ok:
        raise RuntimeError(
            f"API call failed: HTTP {response.status_code}\n"
            f"URL: {response.url}\n"
            f"Response: {response.text[:1000]}"
        )

    return response.json()


def get_total_from_response(data: Dict[str, Any]) -> int:
    """
    SonarQube versions may expose total either as:
      data["paging"]["total"]
    or older style:
      data["total"]
    """

    if "paging" in data and "total" in data["paging"]:
        return int(data["paging"]["total"])

    if "total" in data:
        return int(data["total"])

    return len(data.get("issues", []))


def fetch_issues(
    base_url: str,
    token: str,
    project_key: str,
    branch: Optional[str],
    pull_request: Optional[str],
    resolved: Optional[bool],
    types: Optional[str],
    severities: Optional[str],
    statuses: Optional[str],
    auth_mode: str,
    page_size: int,
) -> Dict[str, Any]:
    all_issues: List[Dict[str, Any]] = []
    all_rules: Dict[str, Dict[str, Any]] = {}
    all_users: Dict[str, Dict[str, Any]] = {}
    all_components: Dict[str, Dict[str, Any]] = {}

    page = 1

    while True:
        params: Dict[str, Any] = {
            "componentKeys": project_key,
            "p": page,
            "ps": page_size,
            "additionalFields": "_all",
        }

        if branch:
            params["branch"] = branch

        if pull_request:
            params["pullRequest"] = pull_request

        if resolved is not None:
            params["resolved"] = str(resolved).lower()

        if types:
            params["types"] = types

        if severities:
            params["severities"] = severities

        if statuses:
            params["statuses"] = statuses

        print(f"Fetching page {page}...", file=sys.stderr)

        data = sonar_get(
            base_url=base_url,
            token=token,
            endpoint="/api/issues/search",
            params=params,
            auth_mode=auth_mode,
        )

        issues = data.get("issues", [])
        all_issues.extend(issues)

        for rule in data.get("rules", []):
            key = rule.get("key")
            if key:
                all_rules[key] = rule

        for user in data.get("users", []):
            login = user.get("login")
            if login:
                all_users[login] = user

        for component in data.get("components", []):
            key = component.get("key")
            if key:
                all_components[key] = component

        total = get_total_from_response(data)

        print(
            f"Fetched {len(all_issues)} / {total} issues",
            file=sys.stderr,
        )

        if len(all_issues) >= total or not issues:
            break

        page += 1

    return {
        "projectKey": project_key,
        "branch": branch,
        "pullRequest": pull_request,
        "total": len(all_issues),
        "issues": all_issues,
        "rules": list(all_rules.values()),
        "users": list(all_users.values()),
        "components": list(all_components.values()),
    }


def issue_to_csv_row(issue: Dict[str, Any]) -> Dict[str, Any]:
    text_range = issue.get("textRange") or {}
    impacts = issue.get("impacts") or []

    impact_summary = "; ".join(
        f"{impact.get('softwareQuality', '')}:{impact.get('severity', '')}"
        for impact in impacts
    )

    return {
        "key": issue.get("key", ""),
        "rule": issue.get("rule", ""),
        "severity": issue.get("severity", ""),
        "type": issue.get("type", ""),
        "issueStatus": issue.get("issueStatus", ""),
        "status": issue.get("status", ""),
        "resolution": issue.get("resolution", ""),
        "component": issue.get("component", ""),
        "project": issue.get("project", ""),
        "line": issue.get("line", ""),
        "startLine": text_range.get("startLine", ""),
        "endLine": text_range.get("endLine", ""),
        "startOffset": text_range.get("startOffset", ""),
        "endOffset": text_range.get("endOffset", ""),
        "message": issue.get("message", ""),
        "effort": issue.get("effort", ""),
        "debt": issue.get("debt", ""),
        "author": issue.get("author", ""),
        "assignee": issue.get("assignee", ""),
        "creationDate": issue.get("creationDate", ""),
        "updateDate": issue.get("updateDate", ""),
        "closeDate": issue.get("closeDate", ""),
        "tags": ";".join(issue.get("tags", []) or []),
        "cleanCodeAttribute": issue.get("cleanCodeAttribute", ""),
        "cleanCodeAttributeCategory": issue.get("cleanCodeAttributeCategory", ""),
        "impacts": impact_summary,
    }


def write_json(data: Dict[str, Any], path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def write_csv(issues: List[Dict[str, Any]], path: Path) -> None:
    rows = [issue_to_csv_row(issue) for issue in issues]

    fieldnames = [
        "key",
        "rule",
        "severity",
        "type",
        "issueStatus",
        "status",
        "resolution",
        "component",
        "project",
        "line",
        "startLine",
        "endLine",
        "startOffset",
        "endOffset",
        "message",
        "effort",
        "debt",
        "author",
        "assignee",
        "creationDate",
        "updateDate",
        "closeDate",
        "tags",
        "cleanCodeAttribute",
        "cleanCodeAttributeCategory",
        "impacts",
    ]

    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export SonarQube issues for a project using the Web API."
    )

    parser.add_argument(
        "--url",
        required=True,
        help="SonarQube base URL, for example https://sonarqube.company.com",
    )

    parser.add_argument(
        "--token",
        required=True,
        help="SonarQube user token.",
    )

    parser.add_argument(
        "--project-key",
        required=True,
        help="SonarQube project key.",
    )

    parser.add_argument(
        "--branch",
        help="Optional branch name, for example developer.",
    )

    parser.add_argument(
        "--pull-request",
        help="Optional pull request id/key.",
    )

    parser.add_argument(
        "--include-resolved",
        action="store_true",
        help="Include resolved/closed issues. By default only unresolved issues are fetched.",
    )

    parser.add_argument(
        "--types",
        help="Comma-separated issue types, for example BUG,VULNERABILITY,CODE_SMELL.",
    )

    parser.add_argument(
        "--severities",
        help="Comma-separated severities, for example BLOCKER,CRITICAL,MAJOR,MINOR,INFO.",
    )

    parser.add_argument(
        "--statuses",
        help="Comma-separated statuses, depending on your SonarQube version.",
    )

    parser.add_argument(
        "--auth-mode",
        choices=["bearer", "basic"],
        default="bearer",
        help="Use bearer for newer SonarQube. Use basic if bearer fails.",
    )

    parser.add_argument(
        "--page-size",
        type=int,
        default=500,
        help="Page size for API pagination. Default: 500.",
    )

    parser.add_argument(
        "--out-json",
        default="sonar-issues.json",
        help="Output JSON file path.",
    )

    parser.add_argument(
        "--out-csv",
        default="sonar-issues.csv",
        help="Output CSV file path.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.branch and args.pull_request:
        raise RuntimeError("Use either --branch or --pull-request, not both.")

    resolved_filter: Optional[bool]

    if args.include_resolved:
        resolved_filter = None
    else:
        resolved_filter = False

    result = fetch_issues(
        base_url=args.url,
        token=args.token,
        project_key=args.project_key,
        branch=args.branch,
        pull_request=args.pull_request,
        resolved=resolved_filter,
        types=args.types,
        severities=args.severities,
        statuses=args.statuses,
        auth_mode=args.auth_mode,
        page_size=args.page_size,
    )

    json_path = Path(args.out_json)
    csv_path = Path(args.out_csv)

    write_json(result, json_path)
    write_csv(result["issues"], csv_path)

    print()
    print("Export complete.")
    print(f"Total issues: {result['total']}")
    print(f"JSON: {json_path.resolve()}")
    print(f"CSV:  {csv_path.resolve()}")


if __name__ == "__main__":
    main()
