import os

from mcp.server.fastmcp import FastMCP

from .tools import diagnosis_qc, medication_qc, surgery_qc

server = FastMCP("MedicalQualityV2", host="127.0.0.1",
                 port=int(os.getenv("MCP_PORT", "8012")))

for tool in (diagnosis_qc, surgery_qc, medication_qc):
    server.add_tool(tool)


if __name__ == "__main__":
    server.run(transport=os.getenv("MCP_TRANSPORT", "stdio"))
