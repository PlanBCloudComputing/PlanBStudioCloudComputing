'''Weather adapter for Plan B Studio (task P1-K1).
Retrieves hourly forecasts from Open-Meteo and handles provider errors before returning validated weather data.'''
import time
import requests
from app import config
class UpstreamError(Exception):
    '''Base exception for weather provider errors.'''
class UpstreamRateLimited(UpstreamError):
   '''Raised when the weather provider rate limits requests.'''
class UpstreamUnavailable(UpstreamError):
    '''Raised when the weather provider cannot be reached.'''
class UpstreamBadResponse(UpstreamError):
    '''Raised when the weather provider returns unusable data.'''

def fetch_forecast(lat, lon, date):
    """Retrieve an hourly weather forecast for a location and date."""
    url = config.OPEN_METEO_BASE_URL + "/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "precipitation_probability,precipitation,wind_speed_10m,temperature_2m",
        "timezone": "auto",
        "start_date": str(date),
        "end_date": str(date)
    }
    for attempt in range(3):
        try:
            response = requests.get(url, params=params, timeout=5)
        except (requests.Timeout, requests.ConnectionError):
            if attempt == 2:
                raise UpstreamUnavailable("Weather provider unavailable")
            time.sleep(0.5)
            continue
        if response.status_code == 429:
            raise UpstreamRateLimited("Weather provider rate limit reached")
        if response.status_code >= 500:
            if attempt == 2:
                raise UpstreamUnavailable("Weather provider unavailable")
            time.sleep(0.5)
            continue
        if response.status_code != 200:
            raise UpstreamBadResponse("Unexpected weather provider response")
        break

    try:
        data = response.json()
        hourly = data["hourly"]
        fields = [
            "time",
            "precipitation_probability",
            "precipitation",
            "wind_speed_10m",
            "temperature_2m"
        ]
        for field in fields:
            if not isinstance(hourly[field], list):
                raise ValueError("Invalid hourly data")
            if not hourly[field] or len(hourly[field]) != len(hourly["time"]):
                raise ValueError("Incorrect number of hourly readings")
            if None in hourly[field]:
                raise ValueError("Missing weather values")
    except (ValueError, KeyError, TypeError):
        raise UpstreamBadResponse("Invalid forecast data")
    return data
