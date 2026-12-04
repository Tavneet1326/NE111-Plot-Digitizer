# NE111 Plot Digitizer

An interactive plot digitizer developed using Python and Streamlit for the NE111 term project at the University of Waterloo.

## Features

- Upload PNG, JPG, GIF and TIF plot images.
- Calibrate linear and logarithmic axes.
- Extract numerical coordinates by clicking on the original plot.
- Create, rename and edit multiple datasets.
- Customize dataset colours and marker visibility.
- Edit numerical data and undo incorrectly selected points.
- Customize axis labels and reconstructed graph titles.
- Export digitized data as CSV files.
- Download reconstructed graphs as PNG images.
- Manage multiple plot workspaces.
- Save and restore projects using JSON files.
- Export multiple plots using a ZIP file.

## How to Use

1. Upload an image of a plot.
2. Select four calibration points on the axes.
3. Enter the corresponding numerical values and axis scales.
4. Lock the calibration.
5. Click on the plot to collect data points.
6. Create additional datasets if required.
7. Review and edit the collected numerical data.
8. Customize the reconstructed graph and export the results.

## Running the Application

Install the project dependencies:

```bash
uv sync
```

Launch the Streamlit application:

```bash
uv run streamlit run app.py
```

## Technologies

Python, Streamlit, NumPy, Pandas, Pillow, Altair and Streamlit Image Coordinates.
