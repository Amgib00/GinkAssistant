# Maps

## Purpose
When an answer is about real places, Gink shows them on a real street map in the chat, with each place's card, photo and directions -- drawn on the device from OpenStreetMap data that comes through Gink's own server.

## Requirements

### Requirement: Real maps in answers
When an answer is about real places, the chat (apps and web app) SHALL show a street map drawn on the device from OpenStreetMap data in Gink's own style, light or dark (night blue) like the app, each place a pin with its rating, or its kind's picture when it has none, and its name under it; there SHALL be no button to press.

#### Scenario: Museums in a city
- **WHEN** an answer about three museums ends with a map block
- **THEN** a street map appears in its place with three named pins and three place cards

#### Scenario: Dark mode
- **WHEN** the person switches Gink to dark while a map is shown
- **THEN** the map redraws in the dark style with the same places

### Requirement: Place cards
Each place SHALL have a card over the bottom of the map with its photo, name, rating and kind, and whether it's open now (or its note), and Directions that open Apple Maps on Apple devices and Google Maps elsewhere. Choosing a card SHALL move the map to that place; choosing it again SHALL open its details; choosing a pin SHALL highlight its card.

#### Scenario: A café without a category
- **WHEN** a place called "Café Sprüngli" comes without a category
- **THEN** its card says Café and its pin has the café picture

#### Scenario: Directions
- **WHEN** someone on Windows taps Directions on a card
- **THEN** Google Maps opens with directions to that place's coordinates

### Requirement: Map data through Gink's server
The map library, style, tiles, letters and place photos SHALL come from Gink's server, cached there and limited per address, so the device never contacts the map or photo services itself; the map SHALL always show "© OpenStreetMap" with OpenMapTiles and OpenFreeMap credits.

#### Scenario: Many pieces from one address
- **WHEN** one address asks for more than 2,400 map pieces in ten minutes
- **THEN** the server answers 429 until the window passes

### Requirement: Picture-square fallback
A device that can't draw vector maps (no WebGL, very little memory, an older browser) or a server without them SHALL get the picture-square map with the same markers and cards.

#### Scenario: No WebGL
- **WHEN** a map appears on a device without WebGL
- **THEN** the picture-square map shows the same numbered places and cards

### Requirement: Calm gestures and a bigger map
Scrolling the chat over a map SHALL scroll the chat (⌘ or Ctrl + scroll, or two fingers on a touch screen, moves the map); a button SHALL open the map bigger over the chat, where plain scrolling zooms, and Esc or the button SHALL close it.

#### Scenario: Scrolling past a map
- **WHEN** someone scrolls the chat with the pointer over a map
- **THEN** the chat scrolls and the map says to use ⌘ + scroll (Ctrl + scroll on other computers) to zoom

### Requirement: Maps for developers
Answers asked with `gink_maps` SHALL include each place's category; `/v1/places/photo` SHALL return a place's picture or 404; the Python and JavaScript SDKs SHALL return `category` from `maps()` and offer `place_photo` / `placePhoto`; `gink map --photos` SHALL print a photo link for each place.

#### Scenario: A place with no picture
- **WHEN** a developer asks `/v1/places/photo` for a place with no Wikipedia picture
- **THEN** the API answers 404 with the code `not_found` and the SDKs return None / null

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

### Requirement: What is known about each place
Gink's server SHALL find, in one request per map, what each place is, its hours, address, phone, website and a photo with its author and licence, from OpenStreetMap and Wikimedia, through Gink's server only, and SHALL never invent any of it.

#### Scenario: A bar in Pikine
- **WHEN** a map shows "Chez VAM" in Pikine and OpenStreetMap has it with opening hours
- **THEN** its card says Bar and whether it's open now, and its details list the hours, address and phone

#### Scenario: Nothing known
- **WHEN** nothing is known about a place
- **THEN** its card shows its kind and note, and its details say nothing more is known yet

### Requirement: Open now from the place's own hours
Whether a place is open SHALL be worked out on the device from the place's hours and its time zone, and opening hours Gink can't read exactly SHALL be shown as written, never guessed.

#### Scenario: Seen again later
- **WHEN** a map seen at 9 PM is looked at again the next morning
- **THEN** a café that opens at 8 AM shows Open with no new request

### Requirement: Ratings only from a ratings source
A place SHALL show a rating only when a ratings source the server's owner set up (Foursquare) has one, with that source's scale and "Powered by Foursquare"; Google's ratings SHALL not be used.

#### Scenario: No ratings source
- **WHEN** the server has no ratings source
- **THEN** every pin shows its kind's picture and no rating anywhere

### Requirement: Photos with what to do there
When two or more places have photos, they SHALL show under the map with what to do there and the photo's credit; Data saver SHALL leave out the photos.

#### Scenario: The grid
- **WHEN** three places on a map have photos
- **THEN** three photos show under the map, each with its tip, and choosing one opens its place

### Requirement: The full map
"Open the full map" SHALL open the map in a page of its own with the places after the # in its address, never sent to a server, where people can search and find places of a kind around the middle of the map.

#### Scenario: Pharmacies around the map
- **WHEN** someone on the full map chooses Pharmacies
- **THEN** real pharmacies around the middle of the map replace the places

### Requirement: Real places in answers
For places of a kind somewhere ("bars near Pikine", "near me"), Gink SHALL find real places on OpenStreetMap before answering and use their exact names and coordinates; "near me" SHALL use the device's city or the saved home place, and Gink SHALL ask where when Location metadata is off.

#### Scenario: Near me with location off
- **WHEN** someone with Location metadata off asks for pharmacies near them
- **THEN** Gink asks which town or neighbourhood they're in and lists no places
