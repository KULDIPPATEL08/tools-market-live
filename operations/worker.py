"""Run one RQ worker per process, using the same settings as the web service."""
from rq import Worker
from rq.serializers import JSONSerializer
from backend.app.api.workspaces import queue

if __name__ == "__main__":
    q = queue()
    Worker([q], connection=q.connection, serializer=JSONSerializer).work()
