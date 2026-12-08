# Code review

## C1: back-end service

| Rank | Problem | Clinic risk |
|---|---|---|
| Critical | Credentials embedded in source | Database compromise and costly credential rotation |
| Critical | SQL concatenates facility and search text | Injection can expose or alter patient records |
| Critical | Facility access relies on caller-supplied facility | Cross-facility disclosure |
| Major | SELECT * and unbounded results | Slow searches on old clinic machines and excess PHI |
| Major | Connection/reader not disposed on every path | Pool exhaustion blocks clinic work |
| Major | Logs include user/search data | Sensitive identifiers leak into log systems |
| Major | No input validation or cancellation | Expensive requests can stall service |
| Minor | No deterministic sort or paging | Results move between requests |

Require the credential removal, parameterized query, and server-derived authorization scope before merge.

Refactor of the worst query boundary (C#-style):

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

The connection string comes from secret configuration; only a summary is selected; scope comes from authenticated context; SQL parameters and deterministic bounded results avoid injection and resource spikes. Search terms are not logged.

## C2: front-end extract

| Rank | Problem | Clinic risk |
|---|---|---|
| Critical | `any`/unchecked response shape | Malformed data can show incorrect patient details |
| Critical | `innerHTML` with server data | Script injection on shared computers |
| Major | Fetch mixed into presentation | Hard to test and inconsistent error handling |
| Major | No cancellation on rapid filter changes | Stale response overwrites current results |
| Major | No loading/empty/error state | Staff cannot tell outage from an empty list |
| Major | Color-only status | Status is missed by color-blind users and screen readers |
| Major | No labels or semantic table | Keyboard and assistive-technology use is difficult |
| Minor | Unbounded list and no pagination | Old machines freeze on large facilities |

The API/client slice addresses typed service calls, safe React text rendering, labels, status words, live states, and bounded responses. I chose C1 for the focused refactor because its security defects can directly expose or change clinical records.
