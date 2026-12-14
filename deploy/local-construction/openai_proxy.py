"""Private CONNECT relay for the isolated Construction app and worker. TLS stays end-to-end."""

import asyncio
import logging

logger = logging.getLogger(__name__)

DESTINATION = b"api.openai.com:443"


async def copy(reader, writer):
    try:
        while data := await asyncio.wait_for(reader.read(65536), timeout=300):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()


async def relay(reader, client):
    upstream = None
    try:
        header = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10)
        line = header.split(b"\r\n", 1)[0].split()
        if (
            len(line) != 3
            or line[:2] != [b"CONNECT", DESTINATION]
            or line[2] not in (b"HTTP/1.0", b"HTTP/1.1")
        ):
            client.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
            await client.drain()
            return
        remote, upstream = await asyncio.wait_for(
            asyncio.open_connection("api.openai.com", 443), timeout=15
        )
        client.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await client.drain()
        await asyncio.gather(copy(reader, upstream), copy(remote, client))
    except (TimeoutError, OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        # Close invalid or interrupted streams without logging any request data.
        logger.info("OpenAI relay stream closed before completion")
    finally:
        if upstream:
            upstream.close()
        client.close()


async def main():
    server = await asyncio.start_server(relay, "0.0.0.0", 8080, limit=8192)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
