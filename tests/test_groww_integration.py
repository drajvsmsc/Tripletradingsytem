import responses

from scanner.groww_client import GrowwClient, GrowwConfig


def test_groww_client_parses_symbols_and_ohlcv():
    config = GrowwConfig(
        base_url="https://api.groww.in",
        symbols_endpoint="/market/v1/symbols",
        ohlcv_endpoint="/market/v1/ohlcv/{symbol}",
        headers_template={"Authorization": "Bearer {api_key}"},
        timeout_sec=5,
        max_retries=0,
        backoff_sec=0.1,
        params={"interval": "1d"},
        param_mapping={"start": "from", "end": "to"},
    )

    client = GrowwClient(config, api_key="test", api_secret="secret")

    with responses.RequestsMock() as rsps:
        rsps.add(
            responses.GET,
            "https://api.groww.in/market/v1/symbols",
            json={"data": ["AAA", "BBB"]},
            status=200,
        )
        rsps.add(
            responses.GET,
            "https://api.groww.in/market/v1/ohlcv/AAA",
            json={
                "data": [
                    {
                        "timestamp": 1700000000000,
                        "open": 10,
                        "high": 12,
                        "low": 9,
                        "close": 11,
                        "volume": 1000,
                    }
                ]
            },
            status=200,
        )

        symbols = client.get_symbols()
        assert symbols == ["AAA", "BBB"]

        frame = client.get_ohlcv("AAA", start="2024-01-01", end="2024-01-10")
        assert not frame.empty
        assert frame.iloc[0]["open"] == 10
