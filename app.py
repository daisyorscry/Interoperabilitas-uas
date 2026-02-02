from flask import Flask, render_template, request, Response, jsonify
import csv
import io
import requests

app = Flask(__name__)

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
IP_GEO_URL = "https://ipapi.co/json/"
NWS_ALERTS_URL = "https://api.weather.gov/alerts/active"


def fetch_json(url, params=None, headers=None):
    resp = requests.get(url, params=params, headers=headers, timeout=12)
    resp.raise_for_status()
    return resp.json()


def fmt(value, suffix=""):
    if value is None:
        return "—"
    return f"{value}{suffix}"


def code_summary(code):
    mapping = {
        0: ("Clear sky", "☀️"),
        1: ("Mainly clear", "🌤️"),
        2: ("Partly cloudy", "⛅"),
        3: ("Overcast", "☁️"),
        45: ("Fog", "🌫️"),
        48: ("Rime fog", "🌫️"),
        51: ("Light drizzle", "🌦️"),
        53: ("Moderate drizzle", "🌦️"),
        55: ("Dense drizzle", "🌧️"),
        56: ("Light freezing drizzle", "🌧️"),
        57: ("Dense freezing drizzle", "🌧️"),
        61: ("Slight rain", "🌧️"),
        63: ("Moderate rain", "🌧️"),
        65: ("Heavy rain", "🌧️"),
        66: ("Light freezing rain", "🌧️"),
        67: ("Heavy freezing rain", "🌧️"),
        71: ("Slight snow", "🌨️"),
        73: ("Moderate snow", "🌨️"),
        75: ("Heavy snow", "🌨️"),
        77: ("Snow grains", "🌨️"),
        80: ("Slight rain showers", "🌦️"),
        81: ("Moderate rain showers", "🌦️"),
        82: ("Violent rain showers", "⛈️"),
        85: ("Slight snow showers", "🌨️"),
        86: ("Heavy snow showers", "🌨️"),
        95: ("Thunderstorm", "⛈️"),
        96: ("Thunderstorm with hail", "⛈️"),
        99: ("Thunderstorm with heavy hail", "⛈️"),
    }
    if code in mapping:
        label, icon = mapping[code]
        return {"label": label, "icon": icon}
    return {"label": "Unknown", "icon": "❓"}


def normalize_unit(unit):
    if unit not in {"metric", "imperial"}:
        return "metric"
    return unit


def unit_labels(unit):
    if unit == "imperial":
        return {"temp": "°F", "wind": " mph", "visibility": " mi"}
    return {"temp": "°C", "wind": " km/h", "visibility": " m"}


def convert_visibility(value, unit):
    if value is None:
        return None
    if unit == "imperial":
        return round(value / 1609.34, 1)
    return value


def build_hourly(hourly, current_time, count=24):
    times = hourly.get("time") or []
    if current_time in times:
        start = times.index(current_time)
    else:
        start = 0
    end = min(start + count, len(times))
    output = []
    for idx in range(start, end):
        output.append(
            {
                "time": times[idx],
                "temperature": hourly.get("temperature_2m", [None])[idx],
                "apparent": hourly.get("apparent_temperature", [None])[idx],
                "humidity": hourly.get("relative_humidity_2m", [None])[idx],
                "wind": hourly.get("wind_speed_10m", [None])[idx],
                "code": hourly.get("weather_code", [None])[idx],
            }
        )
    return output


def geocode_city(city):
    geo_params = {"name": city, "count": 1, "language": "en", "format": "json"}
    geo_data = fetch_json(GEOCODING_URL, params=geo_params)
    results = geo_data.get("results") or []
    return results[0] if results else None


def geocode_search(query, count=5):
    geo_params = {"name": query, "count": count, "language": "en", "format": "json"}
    geo_data = fetch_json(GEOCODING_URL, params=geo_params)
    return geo_data.get("results") or []


def ip_location():
    return fetch_json(IP_GEO_URL)


@app.route("/")
def hello_world():
    return render_template("index.html", unit="metric")


@app.route("/weather")
def weather():
    city = request.args.get("city", "").strip()
    detect = request.args.get("detect") == "1"
    unit = normalize_unit(request.args.get("unit", "metric"))
    ip_data = None
    place = None
    lat = None
    lon = None
    place_name = ""
    country = ""
    admin1 = ""
    country_code = ""

    if not city:
        if not detect:
            return render_template("index.html", error="Please enter a city name.")
        try:
            ip_data = ip_location()
            lat = ip_data.get("latitude")
            lon = ip_data.get("longitude")
            place_name = ip_data.get("city", "")
            admin1 = ip_data.get("region", "")
            country = ip_data.get("country_name", "")
            country_code = (ip_data.get("country_code") or "").upper()
            if (not lat or not lon) and place_name and not city:
                city = place_name
        except requests.RequestException:
            return render_template(
                "index.html",
                error="Location lookup failed. Please type a city name.",
                unit=unit,
            )

    try:
        if not lat or not lon:
            place = geocode_city(city)
            if not place:
                return render_template(
                    "index.html", error="City not found. Try another name.", unit=unit
                )

            lat = place["latitude"]
            lon = place["longitude"]
            place_name = place["name"]
            country = place.get("country", "")
            admin1 = place.get("admin1", "")
            country_code = (place.get("country_code") or "").upper()

        weather_params = {
            "latitude": lat,
            "longitude": lon,
            "current": ",".join(
                [
                    "temperature_2m",
                    "apparent_temperature",
                    "relative_humidity_2m",
                    "wind_speed_10m",
                    "weather_code",
                    "cloud_cover",
                    "visibility",
                ]
            ),
            "hourly": ",".join(
                [
                    "temperature_2m",
                    "apparent_temperature",
                    "relative_humidity_2m",
                    "wind_speed_10m",
                    "weather_code",
                ]
            ),
            "daily": ",".join(
                [
                    "temperature_2m_max",
                    "temperature_2m_min",
                    "sunrise",
                    "sunset",
                    "uv_index_max",
                    "weather_code",
                ]
            ),
            "forecast_days": 7,
            "timezone": "auto",
        }
        if unit == "imperial":
            weather_params["temperature_unit"] = "fahrenheit"
            weather_params["windspeed_unit"] = "mph"
        weather_data = fetch_json(WEATHER_URL, params=weather_params)

        current = weather_data.get("current", {})
        hourly = weather_data.get("hourly", {})
        daily = weather_data.get("daily", {})

        current_temp = current.get("temperature_2m")
        current_wind = current.get("wind_speed_10m")
        current_code = current.get("weather_code")
        current_time = current.get("time")

        humidity = current.get("relative_humidity_2m")
        apparent = current.get("apparent_temperature")
        cloudcover = current.get("cloud_cover")
        visibility = convert_visibility(current.get("visibility"), unit)

        forecast_max = (daily.get("temperature_2m_max") or [None])[0]
        forecast_min = (daily.get("temperature_2m_min") or [None])[0]
        sunrise = (daily.get("sunrise") or [None])[0]
        sunset = (daily.get("sunset") or [None])[0]
        uv_index_max = (daily.get("uv_index_max") or [None])[0]
        code_info = code_summary(current_code)

        hourly_block = build_hourly(hourly, current_time)

        forecast = []
        times = daily.get("time") or []
        max_list = daily.get("temperature_2m_max") or []
        min_list = daily.get("temperature_2m_min") or []
        code_list = daily.get("weather_code") or []
        for idx, day in enumerate(times[:5]):
            forecast.append(
                {
                    "day": day,
                    "max": fmt(
                        max_list[idx] if idx < len(max_list) else None,
                        unit_labels(unit)["temp"],
                    ),
                    "min": fmt(
                        min_list[idx] if idx < len(min_list) else None,
                        unit_labels(unit)["temp"],
                    ),
                    "code": code_list[idx] if idx < len(code_list) else None,
                    "label": code_summary(
                        code_list[idx] if idx < len(code_list) else None
                    )["label"],
                    "icon": code_summary(
                        code_list[idx] if idx < len(code_list) else None
                    )["icon"],
                }
            )

        air_quality = None
        try:
            air_params = {
                "latitude": lat,
                "longitude": lon,
                "current": ",".join(
                    [
                        "us_aqi",
                        "pm2_5",
                        "pm10",
                        "ozone",
                        "nitrogen_dioxide",
                        "sulphur_dioxide",
                        "carbon_monoxide",
                    ]
                ),
                "timezone": "auto",
            }
            air_data = fetch_json(AIR_QUALITY_URL, params=air_params)
            air_current = air_data.get("current", {})
            air_quality = {
                "us_aqi": fmt(air_current.get("us_aqi")),
                "pm2_5": fmt(air_current.get("pm2_5"), " ug/m3"),
                "pm10": fmt(air_current.get("pm10"), " ug/m3"),
                "ozone": fmt(air_current.get("ozone"), " ug/m3"),
                "no2": fmt(air_current.get("nitrogen_dioxide"), " ug/m3"),
                "so2": fmt(air_current.get("sulphur_dioxide"), " ug/m3"),
                "co": fmt(air_current.get("carbon_monoxide"), " ug/m3"),
            }
        except requests.RequestException:
            air_quality = None

        alerts = []
        alerts_note = None
        if country_code == "US":
            try:
                alert_params = {"point": f"{lat},{lon}"}
                headers = {"User-Agent": "SkySnapWeather/1.0 (local demo)"}
                alert_data = fetch_json(NWS_ALERTS_URL, params=alert_params, headers=headers)
                for feature in alert_data.get("features", [])[:3]:
                    props = feature.get("properties", {})
                    alerts.append(
                        {
                            "event": props.get("event") or "Alert",
                            "headline": props.get("headline") or "Details unavailable.",
                            "severity": props.get("severity") or "Unknown",
                            "urgency": props.get("urgency") or "Unknown",
                            "certainty": props.get("certainty") or "Unknown",
                            "effective": fmt(props.get("effective")),
                            "expires": fmt(props.get("expires")),
                            "description": props.get("description") or "",
                        }
                    )
            except requests.RequestException:
                alerts_note = "Alerts are temporarily unavailable."
        else:
            alerts_note = "Alerts are available for U.S. locations only."

        weather = {
            "city": place_name,
            "admin1": admin1,
            "country": country,
            "time": fmt(current_time),
            "temperature": fmt(current_temp, unit_labels(unit)["temp"]),
            "apparent": fmt(apparent, unit_labels(unit)["temp"]),
            "humidity": fmt(humidity, "%"),
            "wind": fmt(current_wind, unit_labels(unit)["wind"]),
            "cloudcover": fmt(cloudcover, "%"),
            "visibility": fmt(visibility, unit_labels(unit)["visibility"]),
            "forecast_max": fmt(forecast_max, unit_labels(unit)["temp"]),
            "forecast_min": fmt(forecast_min, unit_labels(unit)["temp"]),
            "code": current_code,
            "code_label": code_info["label"],
            "code_icon": code_info["icon"],
            "sunrise": fmt(sunrise),
            "sunset": fmt(sunset),
            "uv_index_max": fmt(uv_index_max),
        }

        return render_template(
            "index.html",
            weather=weather,
            forecast=forecast,
            hourly=hourly_block,
            unit=unit,
            air_quality=air_quality,
            alerts=alerts,
            alerts_note=alerts_note,
            ip_data=ip_data,
            weather_lat=lat,
            weather_lon=lon,
        )
    except requests.RequestException:
        return render_template(
            "index.html",
            error="Weather service is unavailable right now. Please try again later.",
            unit=unit,
        )


@app.route("/compare")
def compare():
    unit = normalize_unit(request.args.get("unit", "metric"))
    cities_param = request.args.get("cities", "")
    cities = [c.strip() for c in cities_param.split(",") if c.strip()]
    summaries = []
    errors = []

    for city in cities[:3]:
        try:
            place = geocode_city(city)
            if not place:
                errors.append(f"{city} not found.")
                continue
            lat = place["latitude"]
            lon = place["longitude"]
            country = place.get("country", "")
            admin1 = place.get("admin1", "")

            weather_params = {
                "latitude": lat,
                "longitude": lon,
                "current": ",".join(
                    [
                        "temperature_2m",
                        "apparent_temperature",
                        "relative_humidity_2m",
                        "wind_speed_10m",
                        "weather_code",
                    ]
                ),
                "daily": "temperature_2m_max,temperature_2m_min",
                "forecast_days": 1,
                "timezone": "auto",
            }
            if unit == "imperial":
                weather_params["temperature_unit"] = "fahrenheit"
                weather_params["windspeed_unit"] = "mph"

            data = fetch_json(WEATHER_URL, params=weather_params)
            current = data.get("current", {})
            daily = data.get("daily", {})
            summary = code_summary(current.get("weather_code"))

            summaries.append(
                {
                    "city": place["name"],
                    "admin1": admin1,
                    "country": country,
                    "temp": fmt(current.get("temperature_2m"), unit_labels(unit)["temp"]),
                    "feels": fmt(
                        current.get("apparent_temperature"), unit_labels(unit)["temp"]
                    ),
                    "humidity": fmt(current.get("relative_humidity_2m"), "%"),
                    "wind": fmt(current.get("wind_speed_10m"), unit_labels(unit)["wind"]),
                    "max": fmt(
                        (daily.get("temperature_2m_max") or [None])[0],
                        unit_labels(unit)["temp"],
                    ),
                    "min": fmt(
                        (daily.get("temperature_2m_min") or [None])[0],
                        unit_labels(unit)["temp"],
                    ),
                    "label": summary["label"],
                    "icon": summary["icon"],
                }
            )
        except requests.RequestException:
            errors.append(f"{city} data unavailable.")

    return render_template(
        "index.html",
        compare=summaries,
        compare_errors=errors,
        unit=unit,
        cities_param=cities_param,
    )


@app.route("/download")
def download():
    unit = normalize_unit(request.args.get("unit", "metric"))
    fmt_type = request.args.get("format", "json").lower()
    cities_param = request.args.get("cities", "")
    city = request.args.get("city", "").strip()
    cities = []
    if cities_param:
        cities = [c.strip() for c in cities_param.split(",") if c.strip()]
    elif city:
        cities = [city]

    if not cities:
        return Response("No city provided.", status=400, mimetype="text/plain")

    rows = []
    for name in cities[:3]:
        try:
            place = geocode_city(name)
            if not place:
                continue
            lat = place["latitude"]
            lon = place["longitude"]

            weather_params = {
                "latitude": lat,
                "longitude": lon,
                "current": ",".join(
                    [
                        "temperature_2m",
                        "apparent_temperature",
                        "relative_humidity_2m",
                        "wind_speed_10m",
                        "weather_code",
                    ]
                ),
                "daily": "temperature_2m_max,temperature_2m_min",
                "forecast_days": 1,
                "timezone": "auto",
            }
            if unit == "imperial":
                weather_params["temperature_unit"] = "fahrenheit"
                weather_params["windspeed_unit"] = "mph"

            data = fetch_json(WEATHER_URL, params=weather_params)
            current = data.get("current", {})
            daily = data.get("daily", {})
            summary = code_summary(current.get("weather_code"))

            rows.append(
                {
                    "city": place["name"],
                    "country": place.get("country", ""),
                    "temperature": fmt(
                        current.get("temperature_2m"), unit_labels(unit)["temp"]
                    ),
                    "feels_like": fmt(
                        current.get("apparent_temperature"), unit_labels(unit)["temp"]
                    ),
                    "humidity": fmt(current.get("relative_humidity_2m"), "%"),
                    "wind": fmt(current.get("wind_speed_10m"), unit_labels(unit)["wind"]),
                    "today_max": fmt(
                        (daily.get("temperature_2m_max") or [None])[0],
                        unit_labels(unit)["temp"],
                    ),
                    "today_min": fmt(
                        (daily.get("temperature_2m_min") or [None])[0],
                        unit_labels(unit)["temp"],
                    ),
                    "condition": summary["label"],
                }
            )
        except requests.RequestException:
            continue

    if fmt_type == "csv":
        if not rows:
            return Response("No data available.", status=404, mimetype="text/plain")
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
        return Response(
            buffer.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=weather.csv"},
        )

    if not rows:
        return Response("No data available.", status=404, mimetype="text/plain")
    return jsonify({"unit": unit, "results": rows})


@app.route("/api/geocode")
def api_geocode():
    query = request.args.get("q", "").strip()
    if len(query) < 2:
        return jsonify({"results": []})
    try:
        results = geocode_search(query, count=6)
        payload = []
        for item in results:
            payload.append(
                {
                    "name": item.get("name"),
                    "admin1": item.get("admin1"),
                    "country": item.get("country"),
                    "lat": item.get("latitude"),
                    "lon": item.get("longitude"),
                }
            )
        return jsonify({"results": payload})
    except requests.RequestException:
        return jsonify({"results": []})
