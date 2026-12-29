import logging

# A handler already present stops `configure_logging` from attaching the real log file,
# so test events never mix with real ones.
logging.getLogger("rebate_rag").addHandler(logging.NullHandler())
