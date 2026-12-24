# Defect log

## DEF-01: A NUL character in a text field causes a server error

| Field | Value |
| --- | --- |
| Severity | Medium |
| Where | POST /api/projects (also seen in full name and environment name) |
| Steps | Send {"name": "bad\u0000name"} |
| Expected | 422 validation error |
| Actual | 500 Internal Server Error |
| Cause | PostgreSQL text cannot store the NUL character and the schemas do not reject it |
| Suggested fix | Reject control characters in the shared _strip validators |
| Test | TC-API-10 |
| Status | Open |

## DEF-02: A very large project ID causes a server error

| Field | Value |
| --- | --- |
| Severity | Medium |
| Where | GET /api/projects/{id} |
| Steps | GET /api/projects/99999999999 |
| Expected | 404 or 422 |
| Actual | 500 Internal Server Error |
| Cause | The number does not fit the integer column, and the database error is not handled |
| Suggested fix | Limit the path parameter, for example Path(ge=1, le=2147483647) |
| Test | TC-API-11 |
| Status | Open |

## DEF-03: Wrong message for a full name over 120 characters

| Field | Value |
| --- | --- |
| Severity | Low |
| Where | Register page |
| Steps | Enter a name of 121 characters and submit |
| Expected | A message about the 120-character limit |
| Actual | "Full name is required" |
| Cause | errorsFrom422() in Register.tsx always uses the "required" text for full_name |
| Suggested fix | Show the server message, and add maxLength={120} to the field |
| Test | TC-REG-11 |
| Status | Open |

## DEF-04: Session in a coverage link is lost during sign-in

| Field | Value |
| --- | --- |
| Severity | Low |
| Where | Sign-in redirect |
| Steps | Signed out, open /projects/1/coverage?session=1 and sign in |
| Expected | /projects/1/coverage?session=1 |
| Actual | /projects/1/coverage (all sessions) |
| Cause | RequireAuth.tsx saves only location.pathname |
| Suggested fix | Save location.pathname + location.search |
| Test | TC-COV-02 |
| Status | Open |

## DEF-05: Text typed while API Setup is loading is lost

| Field | Value |
| --- | --- |
| Severity | Medium |
| Where | API Setup page |
| Steps | On a slow connection, open the page and type at once |
| Expected | The typed text is kept |
| Actual | The fields are reset when the data arrives |
| Cause | The fields can be edited before the project, authentication and specification requests finish |
| Suggested fix | Disable the fields, or show the spinner, until loading is complete |
| Test | TC-ENV-07 |
| Status | Open |
