## ADDED Requirements

### Requirement: Vector maps on older engines
Where the current map engine can't run (no WebGL 2, or a browser engine older than 2022), Gink SHALL draw the same vector map with MapLibre 1.15 before falling back to picture squares, and SHALL report a map that couldn't be drawn.

#### Scenario: A Mac on Catalina
- **WHEN** an answer about places is shown in an engine without WebGL 2
- **THEN** a vector map with the places is drawn by the older engine

### Requirement: The website's map is real and its own
The website's home page SHALL show a real vector map drawn from the website's own files (library, style, tiles and letters), over the picture of the same map until it is drawn, and SHALL keep the picture where it can't be drawn.

#### Scenario: A visitor's browser draws it
- **WHEN** the home page opens in a browser with WebGL 2
- **THEN** the map is drawn with the pins on their places and nothing is loaded from another site
