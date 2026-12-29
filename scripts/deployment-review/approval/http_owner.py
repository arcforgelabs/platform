"""Private Cloud Run service. Only the approved service accounts can invoke."""
import json
from flask import Flask, request
from .review import require, ORIGIN


def unique(pairs):
    require(len(pairs) == len(dict(pairs)))
    return dict(pairs)


def create(owner, verify_caller, front, controller):
    require(front and controller and front != controller)
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=150000)

    @app.post("/<operation>")
    def invoke(operation):
        try:
            require(request.content_type == "application/json" and not request.args)
            actor = verify_caller(request.headers.get("Authorization"))
            require(actor == (front if operation in ("begin", "callback", "decision") else controller))
            data = json.loads(request.get_data().decode(), object_pairs_hook=unique)
            require(type(data) is dict)
            if operation == "orders":
                return owner.issue(data), 201
            if operation == "observe":
                require(set(data) == {"payload", "signature"})
                return owner.observe(**data)
            if operation in ("consume", "lookup"):
                require(set(data) == {"binding", "query"})
                return owner.exchange(data["binding"], data["query"], operation == "consume")
            if operation == "begin":
                require(set(data) == {"binding", "browser"})
                return dict(request=owner.begin(data["binding"], data["browser"]))
            if operation == "callback":
                require(set(data) == {"browser", "response"})
                return owner.callback(data["browser"], data["response"])
            require(operation == "decision" and data.pop("origin") == ORIGIN
                    and set(data) == {"browser", "csrf", "choice"})
            return owner.decide(**data)
        except Exception:
            return {"error": "held"}, 409
    return app
