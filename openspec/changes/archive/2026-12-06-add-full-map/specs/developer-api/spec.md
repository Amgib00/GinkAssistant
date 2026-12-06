## ADDED Requirements

### Requirement: Places API
The Developer API SHALL offer GET /v1/places/nearby (q, or kind with near or lat and lon) and POST /v1/places/details (up to 10 places), and chat with "gink_maps" SHALL find real places first; the CLI and both SDKs (0.3.28) SHALL offer them and a link to the full map.

#### Scenario: Pharmacies near Pikine
- **WHEN** a developer calls client.places.nearby("pharmacies", near="Pikine, Senegal")
- **THEN** real pharmacies come back nearest first with whether each is open now, and map_url opens them on the full map
