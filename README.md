# Tel Aviv GIS Data Downloader

A Node.js script that downloads GIS data from Tel Aviv's municipal GIS system. The script replicates the browser-based export functionality and downloads building permits data in multiple formats.

## Features

- Downloads building permits data from Tel Aviv's GIS system
- Exports data in multiple formats:
  - **Shapefile** (.shp, .dbf, .prj, .shx, .cpg) - Standard GIS format
  - **KML** (.kml) - Google Earth format
  - **Excel** (.xlsx) - Spreadsheet format
- Filters out permits that are currently "in process" (בתהליך היתר)
- Automatic retry logic and error handling
- Clean, documented code

## How It Works

The script performs a two-step process:

1. **Initiate Export**: Sends a POST request to `CommonHandler.ashx` with the `ExportLayers` method
2. **Download ZIP**: Downloads the generated ZIP file from `/photos/attachments/{exportId}.zip`

This process was discovered by analyzing the HAR (HTTP Archive) file from the browser's network traffic.

## Usage

### Basic Usage

```bash
node download_gis_data.js
```

### Programmatic Usage

```javascript
const { TelAvivGISDownloader } = require('./download_gis_data');

const downloader = new TelAvivGISDownloader();
downloader.downloadGISData('custom_filename.zip')
    .then(filename => console.log(`Downloaded: ${filename}`))
    .catch(error => console.error('Error:', error));
```

## Requirements

- Node.js (built-in modules only: `fs`, `https`)
- Active internet connection
- Tel Aviv's GIS system must be accessible

## Output

The script downloads a ZIP file containing:

- **Building Permits.shp** - Shapefile geometry
- **Building Permits.dbf** - Database with permit attributes
- **Building Permits.prj** - Coordinate system projection
- **Building Permits.shx** - Shapefile index
- **Building Permits.cpg** - Character encoding
- **export.kml** - KML format for Google Earth
- **export.xlsx** - Excel spreadsheet

## Data Coverage

The script downloads building permits data for a specific area in Tel Aviv:
- **Spatial Reference**: Web Mercator (EPSG:102100)
- **Bounding Box**: 3871750.97, 3775328.20, 3872563.71, 3775871.59
- **Filter**: Excludes permits currently in process

## Error Handling

The script includes robust error handling for:
- Network connectivity issues
- Invalid responses from the server
- Missing export IDs
- Non-ZIP file responses
- File system errors

## Notes

- The session cookies in the script may need to be updated periodically
- The script includes a 3-second delay to allow the export to be processed
- Export IDs are unique and generated with timestamp format: `export_YYYYMMDD_HHMMSS`

## Example Output

```
Step 1: Initiating export...
POST /iview2js4/CommonHandler.ashx - Status: 200
Export initiated: {
  Ret01: 'export_20250704_150250',
  ...
}
Waiting 3 seconds for export to be ready...

Step 2: Downloading ZIP file...
Download URL: /photos/attachments/export_20250704_150250.zip
GET /photos/attachments/export_20250704_150250.zip - Status: 200
Success! Content-Type: application/x-zip-compressed
Response size: 131478 bytes
Successfully downloaded ZIP file!

File saved as: tel_aviv_gis_data_2025-07-04T12-02-55-378Z.zip
File size: 131478 bytes

✅ Download completed successfully!
```

## License

This script is provided as-is for educational and research purposes. Please respect the terms of use of Tel Aviv's GIS system. 