#!/usr/bin/env python3

import argparse
import json
from datetime import date
from getpass import getpass
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener


TITLE = "team03_taxi_dashboard"
SLUG = "team03-taxi-dashboard"
VIZ_TYPE = "echarts_timeseries_bar"


class CsrfTokenParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.token = ""
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "input" and attributes.get("name") == "csrf_token":
            self.token = attributes.get("value", "") or ""


class Superset:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.headers = {"Accept": "application/json",
                        "Referer": self.base_url + "/"}

    def request(self, method, path, body=None):
        headers = self.headers.copy()
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(self.base_url + "/api/v1/" + path,
                          data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=60) as response:
                return json.load(response)
        except HTTPError as error:
            message = ""
            if not path.startswith("security/"):
                try:
                    result = json.load(error)
                    message = str(result.get(
                        "message", result.get("errors", "")))[:600]
                except ValueError:
                    pass
            raise RuntimeError(
                f"{method} {path.split('?')[0]}: HTTP {error.code} {message}".rstrip()) from None
        except (URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            raise RuntimeError(
                f"Connection to {self.base_url}: {reason}. Check the SSH tunnel and the Superset server."
            ) from None

    def login(self, username):
        login_url = self.base_url + "/login/"
        with self.opener.open(login_url, timeout=30) as response:
            initial_token = CsrfTokenParser(
                response.read().decode("utf-8")).token

        fields = {
            "username": username,
            "password": getpass("Пароль Superset: "),
            "csrf_token": initial_token,
        }
        request = Request(login_url, data=urlencode(fields).encode("utf-8"), headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": login_url,
        })
        with self.opener.open(request, timeout=30) as response:
            if urlsplit(response.geturl()).path.rstrip("/").endswith("/login"):
                raise RuntimeError(
                    "Superset returned the sign-in form. Check the credentials in the browser.")
            token = CsrfTokenParser(response.read().decode("utf-8")).token

        if token:
            self.headers["X-CSRFToken"] = token
        elif initial_token:
            raise RuntimeError(
                "No CSRF token in the authenticated Superset page.")

    def find(self, resource, column, value):
        query = urlencode(
            {"q": f"(filters:!((col:{column},opr:eq,value:'{value}')),page_size:2)"})
        results = self.request("GET", f"{resource}/?{query}")["result"]
        if len(results) > 1:
            raise RuntimeError(
                f"Найдено несколько объектов {value}. Проверь их в Superset.")
        return results[0] if results else None

    def save(self, resource, existing, body):
        if existing is None:
            return self.request("POST", f"{resource}/", body)["id"]
        resource_id = existing["id"]
        self.request("PUT", f"{resource}/{resource_id}", body)
        return resource_id


def shared_dataset(client):
    dataset = client.find("dataset", "table_name", "taxi_small")
    if not dataset or dataset.get("schema") != "public":
        raise RuntimeError(
            "Dataset public.taxi_small is not available. Check Datasets in Superset.")

    dataset_id = dataset["id"]
    details = client.request("GET", f"dataset/{dataset_id}")["result"]
    columns = {column["column_name"] for column in details["columns"]}
    missing = {"pickup_day", "vendor_id"} - columns
    if missing:
        raise RuntimeError(
            f"There are no columns {', '.join(sorted(missing))} in public.taxi_small")
    return dataset_id


def chart_definition(dataset_id, title, dimension, orientation, row_limit):
    metric = {
        "expressionType": "SQL",
        "sqlExpression": "COUNT(*)",
        "label": "Поездки",
        "hasCustomLabel": True,
        "optionName": "count_trips",
    }
    by_day = dimension == "pickup_day"
    x_axis = dimension
    if by_day:
        x_axis = {
            "expressionType": "SQL",
            "columnType": "BASE_AXIS",
            "sqlExpression": "TO_CHAR(pickup_day, 'YYYY-MM-DD')",
            "label": "pickup_date_label",
            "hasCustomLabel": True,
            "optionName": "pickup_date_label",
        }
    params = {
        "datasource": f"{dataset_id}__table",
        "viz_type": VIZ_TYPE,
        "x_axis": x_axis,
        "metrics": [metric],
        "groupby": [],
        "adhoc_filters": [],
        "annotation_layers": [],
        "time_range": "No filter",
        "row_limit": row_limit,
        "orientation": orientation,
        "order_desc": True,
        "x_axis_force_categorical": True,
        "x_axis_sort": "name" if by_day else "value",
        "x_axis_sort_asc": by_day,
        "x_axis_title": "Дата" if by_day else "Код перевозчика",
        "y_axis_title": "Число поездок",
        "show_legend": False,
        "show_value": True,
    }
    context = {
        "datasource": {"id": dataset_id, "type": "table"},
        "force": False,
        "queries": [{
            "columns": [x_axis],
            "metrics": [metric],
            "filters": [],
            "orderby": [[x_axis, True]] if by_day else [[metric, False]],
            "row_limit": row_limit,
            "time_range": "No filter",
        }],
        "form_data": params,
        "result_format": "json",
        "result_type": "full",
    }
    return {
        "slice_name": title,
        "viz_type": VIZ_TYPE,
        "datasource_id": dataset_id,
        "datasource_type": "table",
        "params": json.dumps(params),
        "query_context": json.dumps(context),
    }, context


def dashboard_layout(charts):
    layout = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
        "GRID_ID": {"id": "GRID_ID", "type": "GRID", "parents": ["ROOT_ID"], "children": []},
        "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER", "meta": {"text": TITLE}},
    }
    for index, (chart_id, title) in enumerate(charts, 1):
        row = f"ROW-taxi-{index}"
        chart = f"CHART-taxi-{chart_id}"
        layout["GRID_ID"]["children"].append(row)
        layout[row] = {
            "type": "ROW", "id": row, "children": [chart],
            "parents": ["ROOT_ID", "GRID_ID"], "meta": {"background": "BACKGROUND_TRANSPARENT"},
        }
        layout[chart] = {
            "type": "CHART", "id": chart, "children": [], "parents": ["ROOT_ID", "GRID_ID", row],
            "meta": {"chartId": chart_id, "sliceName": title, "width": 12, "height": 38 if index == 1 else 54},
        }
    return layout


def deploy(client):
    dataset_id = shared_dataset(client)
    specs = [
        ("team03 Поездки по дням", "pickup_day", "vertical", 100),
        ("team03 Поездки по перевозчикам", "vendor_id", "horizontal", 20),
    ]
    charts = []
    for title, dimension, orientation, limit in specs:
        params, context = chart_definition(
            dataset_id, title, dimension, orientation, limit)
        result = client.request("POST", "chart/data", context)["result"]
        if not result or not result[0].get("data"):
            raise RuntimeError(f"Визуализация {title} не получила данные.")
        if dimension == "pickup_day":
            try:
                for row in result[0]["data"]:
                    date.fromisoformat(row["pickup_date_label"])
            except (KeyError, TypeError, ValueError):
                raise RuntimeError(
                    "Верхний график должен получить даты в формате YYYY-MM-DD.") from None
        print(f"OK: {title}, строк для графика: {len(result[0]['data'])}")
        charts.append(params)

    dashboard = client.find("dashboard", "slug", SLUG)
    dashboard_id = dashboard["id"] if dashboard else client.save("dashboard", None, {
        "dashboard_title": TITLE, "slug": SLUG, "published": False,
    })

    chart_ids = []
    for params in charts:
        title = params["slice_name"]
        params["dashboards"] = [dashboard_id]
        current = client.find("chart", "slice_name", title)
        chart_ids.append((client.save("chart", current, params), title))

    client.request("PUT", f"dashboard/{dashboard_id}", {
        "position_json": json.dumps(dashboard_layout(chart_ids)),
        "published": True,
    })
    attached = client.request(
        "GET", f"dashboard/{dashboard_id}/charts")["result"]
    if not {chart_id for chart_id, _ in chart_ids}.issubset({chart["id"] for chart in attached}):
        raise RuntimeError("Superset не вернул обе визуализации дашборда.")
    print(f"OK: {client.base_url}/superset/dashboard/{SLUG}/")


def main():
    parser = argparse.ArgumentParser(
        description="Создание дашборда ДЗ7 в учебном Superset")
    parser.add_argument("--url", default="http://127.0.0.1:8088",
                        help="адрес учебного Superset")
    parser.add_argument("--username", default="student",
                        help="логин учебного Superset")
    args = parser.parse_args()

    try:
        client = Superset(args.url)
        client.login(args.username)
        deploy(client)
    except (RuntimeError, ValueError, KeyError, OSError) as error:
        raise SystemExit(f"FAIL: {error}") from None


if __name__ == "__main__":
    main()
