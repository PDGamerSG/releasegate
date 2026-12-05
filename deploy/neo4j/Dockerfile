# Neo4j Community for the ReleaseGate evidence graph, as a Render private service.
#
# The official image reads its password from NEO4J_AUTH as "neo4j/<password>". Render can
# generate a secret but cannot build that string, so the entrypoint composes NEO4J_AUTH
# from NEO4J_PASSWORD before handing over to the image's own entrypoint.
FROM neo4j:2025.09

COPY entrypoint.sh /releasegate/entrypoint.sh
RUN chmod 0755 /releasegate/entrypoint.sh

ENTRYPOINT ["tini", "-g", "--", "/releasegate/entrypoint.sh"]
CMD ["neo4j"]
