# Data centre showcase defaults

## Shot list
| Shot | Needs | Shows |
|---|---|---|
| 01 Approach | the model | building and site from eye level |
| 02 Aerial | the model | campus, plant yard, roof plant |
| 03 Orbit | the model | full context in one move |
| 04 Plant yard | generators or chillers | resilience plant |
| 05 Data hall aisle | racks | a contained aisle from the end |
| 06 Aisle walk | racks | walk down the aisle at eye height |
| 07 Electrical room | UPS, switchgear, PDUs | electrical rooms |
| 08 Cooling | CRAH, CRAC, fan walls | cooling serving the hall |

Shots whose content is missing are skipped and listed in the job result.

## Categories and default finishes
The classifier checks each item's label and metadata values against patterns in
`core/datacentre.py`. Highlights: racks get a dark powder coat, containment and glazing get clear
glass, cooling and electrical plant get equipment white, chilled and condenser water pipes get
blue and green, fire protection gets red, cable tray and busway get galvanised and grey finishes,
the raised floor gets floor tile and the site gets asphalt, paving and grass.

If a model uses different names, run `metadata_keys` and `classify_model`, then write a rules
file that matches the model's own keys (for example `Item_Type` or `Element_Category`).
