FROM docker.io/library/python:3.14-slim@sha256:8548aabd3961a19911cca28aabb3791b9301a018a99af27e5105b49db1b15b12
COPY tofu /usr/bin/tofu
RUN echo 'a325c8c2f6834575e440b03c2ba67f94256072754ac7787fea718be6f01fef6a  /usr/bin/tofu' | sha256sum -c -
WORKDIR /app
COPY scripts/ scripts/
COPY ansible/ ansible/
USER 65532:65532
CMD ["sleep", "90"]
