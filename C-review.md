# Code review

## C1: back-end service

| Rank | Problem | Clinic risk |
|---|---|---|
| Critical | A production `sa` credential and password are hard-coded in source | Anyone with source or logs can gain broad database access; rotation and incident response interrupt clinics |
| Critical | `q`, `facility`, `PatientId`, `VisitDate`, and `Notes` are concatenated into SQL | Crafted input can read, alter, or delete clinical data; malformed notes can also break encounter saving |
| Critical | Search scope comes from caller-controlled `facility`; `userRole` is never used to authorize | A caller can query another facility; clinic staff may see records outside their authorization |
| Critical | `SaveEncounter` inserts and updates without a transaction, then silently ignores every exception | The visit may be saved while the patient summary is stale, or not saved at all while staff believe it succeeded |
| Major | Connections, commands, and readers are not disposed | Repeated searches can exhaust the connection pool and block patient lookup |
| Major | `DueForFollowUp` uses `DateTime.Now` rather than a CAT reference date and checks every visit, not only the latest | Old appointments can put a patient back on the list after a newer visit rescheduled them or set no appointment; timezone/day boundaries can misclassify patients |
| Major | The nested per-patient `GetVisits` call creates an N+1 query pattern; `Search` is unbounded and `LIKE '%%'` | Large facilities can make the list slow or time out, delaying tracing work |
| Major | A patient is appended once per overdue visit, so results can contain duplicates | Staff may call the same patient repeatedly and believe a longer follow-up list exists |
| Major | `SELECT *` returns unnecessary columns; logs include the search text and National ID | Excess personal health information is exposed in memory and logs, and logs can identify a patient |
| Minor | No input limits, cancellation, stable ordering, pagination, or configured overdue threshold | Long searches consume resources; pages are slow and inconsistent, especially on older clinic computers |

## Three merge blockers:
 (1) remove and rotate the embedded privileged credential;
 (2) replace concatenated SQL and enforce facility scope from authenticated identity in every read/write;
 (3) make encounter persistence transactional and return/log a safe failure instead of swallowing exceptions. The refactor below addresses the first two search-boundary risks and bounds the result; encounter persistence still needs its own change before merge.

## Refactor of  back-end service (C#-style):

```csharp
public async Task<IReadOnlyList<PatientSummary>> SearchAsync(
    string query, UserContext user, int page, CancellationToken ct)
{
    var facilityId = user.RequireFacilityId();
    var pattern = $"%{EscapeLike(query.Trim())}%";
    await using var connection = new SqlConnection(_connectionString);
    await connection.OpenAsync(ct);
    const string sql = """
        SELECT id, patient_number, first_name, last_name
        FROM patient
        WHERE facility_id = @facilityId
          AND (first_name LIKE @pattern ESCAPE '\\'
            OR last_name LIKE @pattern ESCAPE '\\')
        ORDER BY last_name, first_name, id
        OFFSET @offset ROWS FETCH NEXT @pageSize ROWS ONLY
        """;
    await using var command = new SqlCommand(sql, connection);
    command.Parameters.AddWithValue("@facilityId", facilityId);
    command.Parameters.AddWithValue("@pattern", pattern);
    command.Parameters.AddWithValue("@offset", (page - 1) * 50);
    command.Parameters.AddWithValue("@pageSize", 50);
    await using var reader = await command.ExecuteReaderAsync(ct);
    var rows = new List<PatientSummary>();
    while (await reader.ReadAsync(ct)) rows.Add(MapSummary(reader));
    return rows;
}
```

The connection string comes from secret configuration; only a summary is selected; scope comes from authenticated context; SQL parameters and deterministic bounded results avoid injection and resource spikes. Search terms are not logged. This focused change does not repair `SaveEncounter` or `DueForFollowUp`; those remain merge blockers as described above.

## C2: front-end extract

| Rank | Problem | Clinic risk |
|---|---|---|
| Critical | Fetch sends `facility=` while the API requires `facility_id=`, then treats the paged response object as an array | The real endpoint rejects the request or the component fails when it calls array methods; staff cannot use the list |
| Critical | `markContacted` sends no Authorization header or required `contacted_at` body, and ignores the response | The API rejects the write, but the UI has already changed the patient locally; staff may believe a contact was recorded when it was not |
| Major | Polls every three seconds for every open screen, without backoff or offline/visibility awareness | At 3,000 concurrent users this can approach 1,000 requests per second, adding avoidable load and wasting intermittent clinic bandwidth |
| Major | Fetches have no `response.ok` checks, catch path, or `finally` for loading | An outage leaves the loading indicator stuck or an unhandled rejection; staff cannot distinguish an empty list from a failed request or retry safely |
| Major | Filter and polling requests are not cancelled or ordered | A slow response for an old facility/filter can overwrite newer results and show the wrong list |
| Major | `any` is used for props, patient state, and handlers; no validation of response shape | API contract changes or malformed data can crash rendering or show incorrect patient details without a useful error |
| Major | `patients.sort(...)` mutates React state in place, then sets the same array reference | State updates become unpredictable; sort behavior is coupled to fetch timing and can produce stale or inconsistent display order |
| Major | There are no page controls or server-side name search; client filtering can only search the current response | Staff may miss patients beyond the first page, while downloading a full facility list would strain 4 GB clinic computers |
| Major | Contact is changed optimistically by mutating `p.contacted` before server acknowledgement | A rejected or lost request creates a false success state and the mutation is not represented by a reliable state update |
| Major | The filter input has no label; loading is not announced; a clickable `div` is not keyboard-operable; status is conveyed only by color | Keyboard and screen-reader users may be unable to search, understand status, or record a contact between patients |
| Minor | Array index is used as the React key | After filtering or sorting, React can associate row state with the wrong patient |
| Minor | The interval effect has no dependency list and is reset on each render | Polling behavior is harder to reason about and may restart unnecessarily during normal interaction |

There is no `innerHTML` in this extract; React escapes interpolated text by default, so I do not rank HTML injection as a finding here. The API/client slice addresses typed responses, service-layer requests, labels, status text, and loading/error states, but this C2 extract's missing facility parameter and broken contact POST would need fixing before it could work with the assessment API. I chose C1 for the focused refactor because its SQL and authorization defects can directly expose or change clinical records.
