"""
services/genesis_vault.py  (WORLD_ENGINE_FAMILY_SAFE_20261207)
==============================================================
The earlier Genesis Vault world script has been retired from the public repository pending a content review.
This stub keeps the import contract (render_genesis_vault) so nothing that imports it breaks.
The previous version is preserved in the owner's private archive and in this repository's history.
"""


def render_genesis_vault() -> None:
    try:
        import streamlit as st
    except ImportError:  # pragma: no cover - streamlit is optional for imports
        return
    st.info("The Genesis Vault world view has been retired from the public repository while its content is reviewed. "
            "The paper research release is in paper-research/.")
