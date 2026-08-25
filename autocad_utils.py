from pyautocad import Autocad, APoint
import os
import re
import comtypes
import sys

class AutoCADHandler:
    def __init__(self, dwg_path):
        # Initialize COM for this thread
        try:
            comtypes.CoInitialize()
        except Exception as e:
            print(f"Warning: CoInitialize failed: {e}")
            
        self.dwg_path = dwg_path
        self.acad = Autocad(create_if_not_exists=True)
        
    def open_dwg(self):
        """Ensures the DWG file is open in AutoCAD."""
        # pyautocad doesn't have a direct 'open' easily, 
        # but we can access the documents collection via COM.
        try:
            docs = self.acad.app.Documents
            for doc in docs:
                if doc.FullName.lower() == self.dwg_path.lower():
                    doc.Activate()
                    return doc
            
            # If not found, open it
            if os.path.exists(self.dwg_path):
                return docs.Open(self.dwg_path)
            else:
                raise FileNotFoundError(f"DWG file not found: {self.dwg_path}")
        except Exception as e:
            print(f"Error opening DWG: {e}")
            return None

    def extract_names_from_layer(self, layer_name):
        """Extracts text objects from a specific layer."""
        self.open_dwg()
        installations = []
        for obj in self.acad.iter_objects(['Text', 'MText']):
            if obj.Layer == layer_name:
                text_content = obj.TextString
                coords = obj.InsertionPoint
                installations.append({
                    'name': text_content,
                    'x': coords[0],
                    'y': coords[1],
                    'z': coords[2]
                })
        return installations

    def _extract_tension(self, layer_name):
        """Helper to extract voltage (kV) from layer name."""
        match = re.search(r'(\d+(?:\.\d+)?)\s*k?V', layer_name, re.IGNORECASE)
        if match:
            return float(match.group(1))
        return None

    def extract_lines(self):
        """Extracts all lines and polylines with their layer and inferred tension."""
        self.open_dwg()
        lines = []
        for obj in self.acad.iter_objects(['Line', 'Polyline', 'LWPolyline']):
            try:
                tension = self._extract_tension(obj.Layer)
                data = {
                    'layer': obj.Layer,
                    'tension': tension,
                    'type': obj.ObjectName
                }
                
                if obj.ObjectName == 'AcDbLine':
                    start = obj.StartPoint
                    end = obj.EndPoint
                    data.update({
                        'start': (start[0], start[1]),
                        'end': (end[0], end[1])
                    })
                elif 'Polyline' in obj.ObjectName:
                    coords = obj.Coordinates
                    points = []
                    # LWPolyline (AcDbPolyline) has 2D coords [x, y, ...]
                    # 3D Polyline (AcDb2dPolyline / AcDb3dPolyline) has [x, y, z, ...]
                    step = 2 if obj.ObjectName == 'AcDbPolyline' else 3
                    for i in range(0, len(coords), step):
                        points.append((coords[i], coords[i+1]))
                    
                    if points:
                        data.update({
                            'start': points[0],
                            'end': points[-1],
                            'points': points
                        })
                
                if 'start' in data:
                    lines.append(data)
            except Exception:
                continue
        return lines

    def get_layer_names(self):
        """Returns a list of all layer names in the active document."""
        layers = []
        for layer in self.acad.doc.Layers:
            layers.append(layer.Name)
        return layers
