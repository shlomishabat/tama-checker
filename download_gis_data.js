const fs = require('fs');
const https = require('https');

/**
 * Tel Aviv GIS Data Downloader
 * 
 * This script downloads GIS data from Tel Aviv's municipal GIS system.
 * The data is exported in multiple formats: Shapefile, KML, and Excel.
 * 
 * The process works in two steps:
 * 1. Initiate export via POST to CommonHandler.ashx with ExportLayers method
 * 2. Download the generated ZIP file from /photos/attachments/{exportId}.zip
 */
class TelAvivGISDownloader {
    constructor() {
        this.baseUrl = 'https://gisn.tel-aviv.gov.il';
        this.headers = {
            'accept': 'application/json, text/javascript, */*; q=0.01',
            'accept-language': 'en-US,en;q=0.9',
            'content-type': 'application/json; charset=UTF-8',
            'cookie': 'f5avraaaaaaaaaaaaaaaa_session_=JHIEDMLCOPJNJKPGJEHAOMMBFEGKDFINGAJDOABGBCIOCGGMFGMELIMPANIIEJPBCJODOKDMNLOKCFPEKDMACLKIELFCKHHNJBAHBBNCEFAGLHFGCOAOGMNGJGPNPOHH; ASP.NET_SessionId=trlhavby53r0oacovmyg4ka4; TLVMuni=236220170.20480.0000; f5avraaaaaaaaaaaaaaaa_session_=LPFFMLCECKBBCDHGDFMLPJEJFEBIIGCKJNNOLHNDNDGPOAIPMNBMFDPHMKNGKLCPGCKDFLKHIJOAALJBJGJAAEBFNLLHMLNDNMHIDFMAICPGDHFNNNCDBCKOMIEHDHED; TS01b5ed87=01447381fc15f462ffeb3d91f64e033ad6c466acfbbcac6d909f9dd75d7a0d3ffdd604af2a65771608d6004769bed038c537a8ac4e517d6caf66bb53005bdd7c694083c0066172e0f8cff1c820988bc9be51503c0f',
            'dnt': '1',
            'origin': 'https://gisn.tel-aviv.gov.il',
            'priority': 'u=1, i',
            'referer': 'https://gisn.tel-aviv.gov.il/iview2js4/index.aspx?street_no=579&extent=3871751,3775328,3872564,3775872&layers=772&back=0&year=2024&opacity=0.9&filters=%5b%7b%22id%22%3a772%2c%22wh%22%3a%22building_stage%20not%20in%20(%27%d7%91%d7%aa%d7%94%d7%9c%d7%99%d7%9a%20%d7%94%d7%99%d7%aa%d7%a8%27)%22%7d%5d',
            'sec-ch-ua': '"Not)A;Brand";v="8", "Chromium";v="138"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"macOS"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-origin',
            'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36',
            'x-requested-with': 'XMLHttpRequest'
        };
    }

    /**
     * Makes an HTTP request to the specified path
     * @param {string} path - The path to request
     * @param {object} payload - Optional POST payload
     * @returns {Promise<object>} Response object with statusCode, headers, and data
     */
    async makeRequest(path, payload = null) {
        return new Promise((resolve, reject) => {
            const postData = payload ? JSON.stringify(payload) : null;
            
            const options = {
                hostname: 'gisn.tel-aviv.gov.il',
                port: 443,
                path: path,
                method: payload ? 'POST' : 'GET',
                headers: {
                    ...this.headers,
                    ...(postData && { 'Content-Length': Buffer.byteLength(postData) })
                }
            };

            const req = https.request(options, (res) => {
                console.log(`${options.method} ${path} - Status: ${res.statusCode}`);
                
                const chunks = [];
                res.on('data', (chunk) => chunks.push(chunk));
                
                res.on('end', () => {
                    const buffer = Buffer.concat(chunks);
                    resolve({
                        statusCode: res.statusCode,
                        headers: res.headers,
                        data: buffer
                    });
                });
            });

            req.on('error', reject);
            if (postData) req.write(postData);
            req.end();
        });
    }

    /**
     * Initiates the export process and returns the export ID
     * @returns {Promise<string>} Export ID for downloading the file
     */
    async initiateExport() {
        const payload = {
            "Method": "ExportLayers",
            "UserName": "unknown",
            "UserRealName": "unknown",
            "Par01": "772", // Building Permits layer
            "Par02": "Building Permits",
            "Par03": "{\"spatialReference\":{\"wkid\":102100},\"xmin\":3871750.9661272224,\"ymin\":3775328.201005599,\"xmax\":3872563.7088540196,\"ymax\":3775871.5909555038}",
            "Par04": "https://gisn.tel-aviv.gov.il/arcgis/rest/services/WM/IView2WM/MapServer",
            "Par05": "",
            "Par06": "1",
            "Par07": "1",
            "Par08": 102100,
            "Par09": "building_stage not in ('בתהליך היתר')" // Filter: not in permit process
        };

        console.log('Step 1: Initiating export...');
        const response = await this.makeRequest('/iview2js4/CommonHandler.ashx', payload);
        
        if (response.statusCode !== 200) {
            throw new Error(`Export initiation failed with status: ${response.statusCode}`);
        }

        const jsonResponse = JSON.parse(response.data.toString());
        console.log('Export initiated:', jsonResponse);
        
        const exportId = jsonResponse.Ret01;
        if (!exportId) {
            throw new Error('No export ID received from server');
        }

        return exportId;
    }

    /**
     * Downloads the ZIP file using the export ID
     * @param {string} exportId - The export ID from the initiation step
     * @returns {Promise<Buffer>} The ZIP file data
     */
    async downloadZipFile(exportId) {
        // Based on HAR file analysis, the download URL pattern is:
        // /photos/attachments/{exportId}.zip
        const downloadUrl = `/photos/attachments/${exportId}.zip`;
        
        console.log('\nStep 2: Downloading ZIP file...');
        console.log(`Download URL: ${downloadUrl}`);
        
        const response = await this.makeRequest(downloadUrl);
        
        if (response.statusCode !== 200) {
            throw new Error(`Download failed with status: ${response.statusCode}`);
        }

        const contentType = response.headers['content-type'] || '';
        console.log(`Success! Content-Type: ${contentType}`);
        console.log(`Response size: ${response.data.length} bytes`);
        
        // Verify it's a ZIP file
        const isZipFile = contentType.includes('application/zip') || 
                         contentType.includes('application/x-zip-compressed') ||
                         contentType.includes('application/octet-stream') ||
                         (response.data.length > 4 && response.data[0] === 0x50 && response.data[1] === 0x4B);
        
        if (!isZipFile) {
            throw new Error('Response is not a ZIP file');
        }

        console.log('Successfully downloaded ZIP file!');
        return response.data;
    }

    /**
     * Main method to download GIS data
     * @param {string} outputFilename - Optional custom filename
     * @returns {Promise<string>} Path to the downloaded file
     */
    async downloadGISData(outputFilename = null) {
        try {
            // Step 1: Initiate export and get export ID
            const exportId = await this.initiateExport();
            
            // Step 2: Wait for export to be ready
            console.log('Waiting 3 seconds for export to be ready...');
            await new Promise(resolve => setTimeout(resolve, 3000));

            // Step 3: Download the ZIP file
            const zipData = await this.downloadZipFile(exportId);

            // Step 4: Save the file
            const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
            const filename = outputFilename || `tel_aviv_gis_data_${timestamp}.zip`;
            
            fs.writeFileSync(filename, zipData);
            console.log(`\nFile saved as: ${filename}`);
            console.log(`File size: ${zipData.length} bytes`);
            
            return filename;
            
        } catch (error) {
            console.error('Download failed:', error.message);
            throw error;
        }
    }
}

// Usage example
if (require.main === module) {
    const downloader = new TelAvivGISDownloader();
    
    downloader.downloadGISData()
        .then((filename) => {
            console.log(`\n✅ Download completed successfully: ${filename}`);
            console.log('\nThe ZIP file contains:');
            console.log('- Shapefile format (.shp, .dbf, .prj, .shx, .cpg)');
            console.log('- KML format (.kml)');
            console.log('- Excel format (.xlsx)');
        })
        .catch((error) => {
            console.error('❌ Download failed:', error);
            process.exit(1);
        });
} 