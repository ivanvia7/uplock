import httpx
import pytest

from uplock.pypi import PyPIClient


def answer(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"info": {"version": "0.28.1"}})


def test_latest_reads_version_from_json() -> None:
    client = PyPIClient(httpx.Client(transport=httpx.MockTransport(answer)), backoff=0)

    assert client.latest("httpx") == "0.28.1"


def test_latest_retries_after_network_error() -> None:
    calls: list[httpx.Request] = []

    def flaky(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("network down")
        return answer(request)

    client = PyPIClient(httpx.Client(transport=httpx.MockTransport(flaky)), backoff=0)

    assert client.latest("httpx") == "0.28.1"
    assert len(calls) == 2


def test_latest_gives_up_after_3_tries() -> None:
    calls: list[httpx.Request] = []

    def down(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ConnectError("network down")

    client = PyPIClient(httpx.Client(transport=httpx.MockTransport(down)), backoff=0)

    with pytest.raises(httpx.ConnectError):
        client.latest("httpx")
    assert len(calls) == 3
