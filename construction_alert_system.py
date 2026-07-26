#!/usr/bin/env python3
"""
Tel Aviv Construction Alert System

This script monitors construction activity (TAMA 38, urban renewal, etc.) near registered addresses
by processing GIS data from Tel Aviv municipality and alerting users about nearby projects.

Author: Construction Alert System
Date: 2025-07-04
"""

import os
import sys
import logging
from pathlib import Path
from typing import Optional, Tuple, List, Dict, Any
import warnings
warnings.filterwarnings('ignore')

import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError
import time
import json
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('construction_alerts.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


class ConstructionAlertSystem:
    """Main class for the construction alert system."""
    
    def __init__(self, shapefile_path: str, cache_dir: str = "cache"):
        """
        Initialize the construction alert system.
        
        Args:
            shapefile_path: Path to the shapefile containing construction data
            cache_dir: Directory to store cached geocoding results
        """
        self.shapefile_path = shapefile_path
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.geocoder = Nominatim(user_agent="tel_aviv_construction_alerts")
        self.geocoding_cache = self._load_geocoding_cache()
        
        # Relevant fields to keep from the shapefile
        self.relevant_fields = [
            'address', 'project_type', 'status', 'submission_date', 
            'geometry', 'building_stage', 'street_name', 'house_number',
            'project_name', 'permit_number', 'area_sqm'
        ]
        
    def _load_geocoding_cache(self) -> Dict[str, Dict[str, float]]:
        """Load cached geocoding results to avoid repeated API calls."""
        cache_file = self.cache_dir / "geocoding_cache.json"
        if cache_file.exists():
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to load geocoding cache: {e}")
        return {}
    
    def _save_geocoding_cache(self):
        """Save geocoding results to cache."""
        cache_file = self.cache_dir / "geocoding_cache.json"
        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(self.geocoding_cache, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"Failed to save geocoding cache: {e}")
    
    def load_shapefile(self) -> gpd.GeoDataFrame:
        """
        Load and process the shapefile containing construction data.
        
        Returns:
            GeoDataFrame with construction data
        """
        logger.info(f"Loading shapefile: {self.shapefile_path}")
        
        try:
            # Load the shapefile
            gdf = gpd.read_file(self.shapefile_path)
            logger.info(f"Loaded {len(gdf)} records from shapefile")
            
            # Log available columns for debugging
            logger.info(f"Available columns: {list(gdf.columns)}")
            
            return gdf
            
        except Exception as e:
            logger.error(f"Failed to load shapefile: {e}")
            raise
    
    def clean_and_normalize_data(self, gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
        """
        Clean and normalize the dataset, keeping only relevant fields.
        
        Args:
            gdf: Raw GeoDataFrame from shapefile
            
        Returns:
            Cleaned GeoDataFrame with standardized fields
        """
        logger.info("Cleaning and normalizing dataset...")
        
        # Create a mapping of actual column names to standardized names
        column_mapping = {}
        available_cols = [col.lower() for col in gdf.columns]
        
        # Try to find relevant columns (case-insensitive)
        field_mappings = {
            'address': ['address', 'full_address', 'street_addr', 'location'],
            'project_type': ['project_type', 'type', 'category', 'permit_type'],
            'status': ['status', 'stage', 'building_stage', 'permit_status'],
            'submission_date': ['submission_date', 'date', 'submit_date', 'created_date'],
            'street_name': ['street_name', 'street', 'road_name'],
            'house_number': ['house_number', 'house_num', 'building_num', 'number'],
            'project_name': ['project_name', 'name', 'description', 'details'],
            'permit_number': ['permit_number', 'permit_id', 'id', 'reference'],
            'area_sqm': ['area_sqm', 'area', 'size', 'square_meters']
        }
        
        # Find matching columns
        for standard_field, possible_names in field_mappings.items():
            for possible_name in possible_names:
                if possible_name in available_cols:
                    actual_col = gdf.columns[available_cols.index(possible_name)]
                    column_mapping[standard_field] = actual_col
                    break
        
        # Always keep geometry
        column_mapping['geometry'] = 'geometry'
        
        # Select and rename columns
        available_mappings = {k: v for k, v in column_mapping.items() if v in gdf.columns}
        
        if not available_mappings:
            logger.warning("No relevant columns found, keeping all columns")
            cleaned_gdf = gdf.copy()
        else:
            logger.info(f"Found mappings: {available_mappings}")
            cleaned_gdf = gdf[list(available_mappings.values())].copy()
            cleaned_gdf.rename(columns={v: k for k, v in available_mappings.items()}, inplace=True)
        
        # Create address field if it doesn't exist
        if 'address' not in cleaned_gdf.columns:
            if 'street_name' in cleaned_gdf.columns and 'house_number' in cleaned_gdf.columns:
                cleaned_gdf['address'] = cleaned_gdf['street_name'].astype(str) + ' ' + cleaned_gdf['house_number'].astype(str)
            else:
                cleaned_gdf['address'] = 'Unknown Address'
        
        # Fill missing values
        string_columns = cleaned_gdf.select_dtypes(include=['object']).columns
        for col in string_columns:
            if col != 'geometry':
                cleaned_gdf[col] = cleaned_gdf[col].fillna('Unknown')
        
        # Convert date columns
        if 'submission_date' in cleaned_gdf.columns:
            try:
                cleaned_gdf['submission_date'] = pd.to_datetime(cleaned_gdf['submission_date'], errors='coerce')
            except Exception as e:
                logger.warning(f"Failed to convert submission_date: {e}")
        
        logger.info(f"Cleaned dataset has {len(cleaned_gdf)} records with columns: {list(cleaned_gdf.columns)}")
        return cleaned_gdf
    
    def convert_to_epsg_3857(self, gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
        """
        Convert the GeoDataFrame to EPSG:3857 (Web Mercator) for metric calculations.
        
        Args:
            gdf: GeoDataFrame to convert
            
        Returns:
            GeoDataFrame in EPSG:3857 coordinate system
        """
        logger.info(f"Converting CRS from {gdf.crs} to EPSG:3857")
        
        try:
            # Convert to EPSG:3857 (Web Mercator)
            gdf_projected = gdf.to_crs(epsg=3857)
            logger.info("Successfully converted to EPSG:3857")
            return gdf_projected
            
        except Exception as e:
            logger.error(f"Failed to convert CRS: {e}")
            raise
    
    def geocode_address(self, address: str) -> Optional[Point]:
        """
        Convert an address in Tel Aviv to a geographic Point using OpenStreetMap.
        
        Args:
            address: Address string to geocode
            
        Returns:
            Point object with coordinates or None if geocoding fails
        """
        # Check cache first
        cache_key = f"tel aviv, israel, {address.lower().strip()}"
        if cache_key in self.geocoding_cache:
            cached = self.geocoding_cache[cache_key]
            return Point(cached['lon'], cached['lat'])
        
        # Format address for Tel Aviv
        full_address = f"{address}, Tel Aviv, Israel"
        
        try:
            logger.info(f"Geocoding address: {full_address}")
            
            # Add delay to respect rate limits
            time.sleep(1)
            
            location = self.geocoder.geocode(full_address, timeout=10)
            
            if location:
                point = Point(location.longitude, location.latitude)
                
                # Cache the result
                self.geocoding_cache[cache_key] = {
                    'lat': location.latitude,
                    'lon': location.longitude,
                    'display_name': location.address
                }
                self._save_geocoding_cache()
                
                logger.info(f"Successfully geocoded: {location.address}")
                return point
            else:
                logger.warning(f"No results found for address: {full_address}")
                return None
                
        except (GeocoderTimedOut, GeocoderServiceError) as e:
            logger.error(f"Geocoding failed for {full_address}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error geocoding {full_address}: {e}")
            return None
    
    def get_projects_near_home(self, home_point: Point, gdf: gpd.GeoDataFrame, radius_m: int) -> gpd.GeoDataFrame:
        """
        Find construction projects within a specified radius of a home location.
        
        Args:
            home_point: Point representing the home location
            gdf: GeoDataFrame with construction projects (must be in EPSG:3857)
            radius_m: Radius in meters to search within
            
        Returns:
            GeoDataFrame containing only projects within the radius
        """
        logger.info(f"Searching for projects within {radius_m}m of home location")
        
        try:
            # Convert home point to EPSG:3857
            home_gdf = gpd.GeoDataFrame([1], geometry=[home_point], crs='EPSG:4326')
            home_gdf_projected = home_gdf.to_crs(epsg=3857)
            home_point_projected = home_gdf_projected.geometry.iloc[0]
            
            # Calculate distances
            distances = gdf.geometry.distance(home_point_projected)
            
            # Filter projects within radius
            nearby_projects = gdf[distances <= radius_m].copy()
            nearby_projects['distance_m'] = distances[distances <= radius_m]
            
            # Sort by distance
            nearby_projects = nearby_projects.sort_values('distance_m')
            
            logger.info(f"Found {len(nearby_projects)} projects within {radius_m}m radius")
            return nearby_projects
            
        except Exception as e:
            logger.error(f"Error finding nearby projects: {e}")
            raise
    
    def print_project_summary(self, projects: gpd.GeoDataFrame, home_address: str):
        """
        Print a summary of matching projects.
        
        Args:
            projects: GeoDataFrame with nearby projects
            home_address: The home address being monitored
        """
        print(f"\n{'='*80}")
        print(f"CONSTRUCTION ACTIVITY ALERT - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*80}")
        print(f"Home Address: {home_address}")
        print(f"Found {len(projects)} construction projects nearby")
        print(f"{'='*80}")
        
        if len(projects) == 0:
            print("✅ No construction projects found in the specified radius.")
            return
        
        for idx, project in projects.iterrows():
            print(f"\n🏗️  PROJECT #{idx + 1}")
            print(f"   Address: {project.get('address', 'Unknown')}")
            print(f"   Type: {project.get('project_type', 'Unknown')}")
            print(f"   Status: {project.get('status', 'Unknown')}")
            print(f"   Distance: {project.get('distance_m', 0):.0f}m from home")
            
            if 'submission_date' in project and pd.notna(project['submission_date']):
                print(f"   Submission Date: {project['submission_date'].strftime('%Y-%m-%d')}")
            
            if 'project_name' in project and project['project_name'] != 'Unknown':
                print(f"   Project Name: {project['project_name']}")
            
            if 'permit_number' in project and project['permit_number'] != 'Unknown':
                print(f"   Permit Number: {project['permit_number']}")
            
            if 'area_sqm' in project and pd.notna(project['area_sqm']):
                print(f"   Area: {project['area_sqm']} sqm")
            
            print(f"   {'-' * 50}")
    
    def save_to_geojson(self, projects: gpd.GeoDataFrame, output_path: str):
        """
        Save the filtered results as a GeoJSON file.
        
        Args:
            projects: GeoDataFrame to save
            output_path: Path for the output GeoJSON file
        """
        try:
            # Convert back to EPSG:4326 for GeoJSON
            projects_wgs84 = projects.to_crs(epsg=4326)
            
            # Clean up data types for JSON serialization
            for col in projects_wgs84.columns:
                if col != 'geometry':
                    if projects_wgs84[col].dtype == 'object':
                        projects_wgs84[col] = projects_wgs84[col].astype(str)
                    elif pd.api.types.is_datetime64_any_dtype(projects_wgs84[col]):
                        projects_wgs84[col] = projects_wgs84[col].dt.strftime('%Y-%m-%d')
            
            projects_wgs84.to_file(output_path, driver='GeoJSON')
            logger.info(f"Saved {len(projects_wgs84)} projects to {output_path}")
            
        except Exception as e:
            logger.error(f"Failed to save GeoJSON: {e}")
            raise
    
    def run_alert_check(self, home_address: str, radius_m: int = 1000, save_geojson: bool = True) -> gpd.GeoDataFrame:
        """
        Run the complete alert check process.
        
        Args:
            home_address: Address to monitor
            radius_m: Radius in meters to search within
            save_geojson: Whether to save results as GeoJSON
            
        Returns:
            GeoDataFrame with nearby projects
        """
        logger.info(f"Starting construction alert check for: {home_address}")
        
        # Step 1: Load shapefile
        gdf = self.load_shapefile()
        
        # Step 2: Clean and normalize data
        cleaned_gdf = self.clean_and_normalize_data(gdf)
        
        # Step 3: Convert to EPSG:3857
        projected_gdf = self.convert_to_epsg_3857(cleaned_gdf)
        
        # Step 4: Geocode home address
        home_point = self.geocode_address(home_address)
        if home_point is None:
            logger.error(f"Failed to geocode home address: {home_address}")
            return gpd.GeoDataFrame()
        
        # Step 5: Find nearby projects
        nearby_projects = self.get_projects_near_home(home_point, projected_gdf, radius_m)
        
        # Step 6: Print summary
        self.print_project_summary(nearby_projects, home_address)
        
        # Step 7: Save to GeoJSON if requested
        if save_geojson and len(nearby_projects) > 0:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_path = f"nearby_construction_{timestamp}.geojson"
            self.save_to_geojson(nearby_projects, output_path)
        
        return nearby_projects


def main():
    """Main function to run the construction alert system."""
    
    # Configuration
    SHAPEFILE_PATH = "Building Permits.shp"  # Adjust path as needed
    HOME_ADDRESS = "Rothschild Boulevard 1, Tel Aviv"  # Example address
    RADIUS_METERS = 1500  # 1.5km radius
    
    # Check if shapefile exists
    if not os.path.exists(SHAPEFILE_PATH):
        print(f"❌ Shapefile not found: {SHAPEFILE_PATH}")
        print("Please ensure you have extracted the ZIP file downloaded from the GIS system.")
        print("The shapefile should be named 'Building Permits.shp' or update the SHAPEFILE_PATH variable.")
        return
    
    try:
        # Initialize the alert system
        alert_system = ConstructionAlertSystem(SHAPEFILE_PATH)
        
        # Run the alert check
        nearby_projects = alert_system.run_alert_check(
            home_address=HOME_ADDRESS,
            radius_m=RADIUS_METERS,
            save_geojson=True
        )
        
        print(f"\n✅ Alert check completed successfully!")
        print(f"Found {len(nearby_projects)} projects within {RADIUS_METERS}m of {HOME_ADDRESS}")
        
    except Exception as e:
        logger.error(f"Alert system failed: {e}")
        print(f"❌ Alert system failed: {e}")
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main()) 