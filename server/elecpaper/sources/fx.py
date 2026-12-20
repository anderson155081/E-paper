import httpx

URL = "https://open.er-api.com/v6/latest/USD"


async def fetch_usd_twd(client: httpx.AsyncClient) -> float:
    r = await client.get(URL, timeout=10)
    r.raise_for_status()
    return float(r.json()["rates"]["TWD"])
