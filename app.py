import streamlit as st

# Change this colour to test the pipeline later
BACKGROUND_COLOUR = "#FDE8E8"

st.markdown(
    f"""
    <style>
    .stApp {{
        background-color: {BACKGROUND_COLOUR};
    }}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("AWS Pipeline Demo")
st.write("This Streamlit app is deployed by CodePipeline to Elastic Beanstalk.")
st.success(f"Background colour: {BACKGROUND_COLOUR}")