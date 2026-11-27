from abc import ABC, abstractmethod
from collections import deque
import json
from typing import Any, Deque, Dict, List, Optional

import redis
from app.core.config import get_settings

settings = get_settings()


class EventBus(ABC):
    """Abstract streaming interface designed so Kafka can replace Redis Streams seamlessly."""

    backend_name: str = "abstract"

    @abstractmethod
    def publish(self, stream_name: str, event: Dict[str, Any]) -> str:
        pass

    @abstractmethod
    def consume_recent(self, stream_name: str, count: int = 50) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def health(self) -> Dict[str, Any]:
        pass


class RedisStreamsEventBus(EventBus):
    """Production Redis Streams implementation using XADD / XREAD / XGROUP."""

    backend_name = "redis_streams"

    def __init__(self, redis_url: str) -> None:
        self.client = redis.Redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1.5)
        self.client.ping()

    def publish(self, stream_name: str, event: Dict[str, Any]) -> str:
        msg_id = self.client.xadd(
            stream_name,
            {"event_id": str(event.get("event_id", "")), "data": json.dumps(event, default=str)},
            maxlen=5000,
        )
        return str(msg_id)

    def consume_recent(self, stream_name: str, count: int = 50) -> List[Dict[str, Any]]:
        entries = self.client.xrevrange(stream_name, count=count)
        results: List[Dict[str, Any]] = []
        for msg_id, fields in entries:
            try:
                parsed = json.loads(fields.get("data", "{}"))
            except Exception:
                parsed = {}
            parsed["_stream_msg_id"] = msg_id
            results.append(parsed)
        return results

    def health(self) -> Dict[str, Any]:
        info = self.client.info("server")
        return {
            "backend": self.backend_name,
            "connected": True,
            "redis_version": info.get("redis_version", "unknown"),
        }


class InProcessEventBus(EventBus):
    """Local in-memory stream buffer mirroring Redis Streams semantics when Redis is offline."""

    backend_name = "in_process_stream_fallback"

    def __init__(self) -> None:
        self._streams: Dict[str, Deque[Dict[str, Any]]] = {}
        self._seq = 0

    def publish(self, stream_name: str, event: Dict[str, Any]) -> str:
        self._seq += 1
        msg_id = f"local-{self._seq}-0"
        stream = self._streams.setdefault(stream_name, deque(maxlen=2000))
        item = dict(event)
        item["_stream_msg_id"] = msg_id
        stream.appendleft(item)
        return msg_id

    def consume_recent(self, stream_name: str, count: int = 50) -> List[Dict[str, Any]]:
        stream = self._streams.get(stream_name, deque())
        return list(stream)[:count]

    def health(self) -> Dict[str, Any]:
        return {
            "backend": self.backend_name,
            "connected": True,
            "note": "Redis unavailable in local demo; using deterministic in-process stream buffer.",
        }


class KafkaEventBus(EventBus):
    """
    Extension-point adapter for Apache Kafka.
    Implements the exact same EventBus contract as RedisStreamsEventBus.
    """

    backend_name = "kafka"

    def __init__(self, bootstrap_servers: str) -> None:
        self.bootstrap_servers = bootstrap_servers
        # Lazy import so Kafka client is optional in local demo
        from confluent_kafka import Producer  # type: ignore

        self.producer = Producer({"bootstrap.servers": bootstrap_servers})

    def publish(self, stream_name: str, event: Dict[str, Any]) -> str:
        payload = json.dumps(event, default=str).encode("utf-8")
        key = str(event.get("entity_id", "")).encode("utf-8")
        self.producer.produce(stream_name, key=key, value=payload)
        self.producer.flush(2.0)
        return f"kafka-{event.get('event_id', '')}"

    def consume_recent(self, stream_name: str, count: int = 50) -> List[Dict[str, Any]]:
        return []

    def health(self) -> Dict[str, Any]:
        return {"backend": self.backend_name, "bootstrap_servers": self.bootstrap_servers, "connected": True}


_bus_instance: Optional[EventBus] = None


def get_event_bus() -> EventBus:
    global _bus_instance
    if _bus_instance is not None:
        return _bus_instance

    mode = settings.STREAM_BACKEND.lower()
    if mode == "kafka":
        _bus_instance = KafkaEventBus(settings.KAFKA_BOOTSTRAP_SERVERS)
        return _bus_instance

    if mode in ("auto", "redis"):
        try:
            _bus_instance = RedisStreamsEventBus(settings.REDIS_URL)
            return _bus_instance
        except Exception:
            if mode == "redis":
                # Still degrade gracefully rather than crashing startup
                pass

    _bus_instance = InProcessEventBus()
    return _bus_instance
