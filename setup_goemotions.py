#!/usr/bin/env python3
"""
Setup script for GoEmotions ONNX model.

This script handles the one-time export of the GoEmotions model to ONNX format
for optimized CPU inference.

Usage:
    python3 setup_goemotions.py

Requirements:
    - transformers
    - optimum[onnxruntime]
    - onnx
    - onnxruntime

Author: AI Assistant
Date: September 2025
"""

import os
import sys
import subprocess
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
MODEL_ID = "SamLowe/roberta-base-go_emotions"
ONNX_DIR = "goemo-onnx"
ONNX_PATH = f"{ONNX_DIR}/model.onnx"

def check_dependencies():
    """Check if required packages are installed."""
    required_packages = [
        "transformers",
        "optimum",
        "onnx",
        "onnxruntime",
    ]
    
    missing_packages = []
    
    for package in required_packages:
        try:
            __import__(package)
            logger.info(f"✓ {package} is installed")
        except ImportError:
            missing_packages.append(package)
            logger.warning(f"✗ {package} is missing")
    
    if missing_packages:
        logger.error("Missing required packages. Please install them:")
        logger.error(f"pip install {' '.join(missing_packages)}")
        if "optimum" in missing_packages:
            logger.error("For optimum, use: pip install optimum[onnxruntime]")
        return False
    
    return True

def export_model():
    """Export the GoEmotions model to ONNX format."""
    try:
        logger.info(f"Exporting {MODEL_ID} to ONNX format...")
        logger.info(f"Output directory: {ONNX_DIR}")
        
        # Prepare the export command
        cmd = [
            "optimum-cli", "export", "onnx",
            "--model", MODEL_ID,
            "--task", "text-classification",
            ONNX_DIR
        ]
        
        logger.info(f"Running command: {' '.join(cmd)}")
        
        # Run the export
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True
        )
        
        logger.info("Export completed successfully!")
        logger.info(f"Model exported to: {ONNX_PATH}")
        
        return True
        
    except subprocess.CalledProcessError as e:
        logger.error(f"Export failed with return code {e.returncode}")
        logger.error(f"stdout: {e.stdout}")
        logger.error(f"stderr: {e.stderr}")
        return False
    except FileNotFoundError:
        logger.error("optimum-cli command not found. Make sure optimum is installed:")
        logger.error("pip install optimum[onnxruntime]")
        return False
    except Exception as e:
        logger.error(f"Unexpected error during export: {e}")
        return False

def verify_export():
    """Verify that the ONNX model was exported correctly."""
    try:
        import onnx
        import onnxruntime as ort
        
        # Check if model file exists
        if not Path(ONNX_PATH).exists():
            logger.error(f"ONNX model file not found: {ONNX_PATH}")
            return False
        
        # Try to load the ONNX model
        logger.info("Verifying ONNX model...")
        model = onnx.load(ONNX_PATH)
        onnx.checker.check_model(model)
        logger.info("✓ ONNX model is valid")
        
        # Try to create an ONNX Runtime session
        session = ort.InferenceSession(ONNX_PATH, providers=["CPUExecutionProvider"])
        logger.info("✓ ONNX Runtime can load the model")
        
        # Print model info
        input_names = [inp.name for inp in session.get_inputs()]
        output_names = [out.name for out in session.get_outputs()]
        logger.info(f"Model inputs: {input_names}")
        logger.info(f"Model outputs: {output_names}")
        
        return True
        
    except Exception as e:
        logger.error(f"Model verification failed: {e}")
        return False

def test_model():
    """Test the exported model with a simple example."""
    try:
        logger.info("Testing the exported model...")
        
        # Import the goemotions module
        from goemotions import GoEmotionsONNX
        
        # Initialize model
        model = GoEmotionsONNX()
        
        # Test with a simple joke
        test_text = "Why don't scientists trust atoms? Because they make up everything!"
        result = model.funniness_score(test_text)
        
        logger.info(f"Test successful!")
        logger.info(f"Test text: {test_text}")
        logger.info(f"Funniness score: {result['score']:.3f}")
        logger.info(f"Components: {result['components']}")
        
        return True
        
    except Exception as e:
        logger.error(f"Model test failed: {e}")
        return False

def main():
    """Main setup function."""
    logger.info("GoEmotions ONNX Setup")
    logger.info("=" * 50)
    
    # Check if model already exists
    if Path(ONNX_PATH).exists():
        logger.info(f"ONNX model already exists at {ONNX_PATH}")
        verify_result = verify_export()
        if verify_result:
            logger.info("Existing model is valid. Testing...")
            test_result = test_model()
            if test_result:
                logger.info("Setup is complete and working!")
                return
            else:
                logger.warning("Model test failed. Re-exporting...")
        else:
            logger.warning("Existing model is invalid. Re-exporting...")
    
    # Check dependencies
    logger.info("Checking dependencies...")
    if not check_dependencies():
        logger.error("Please install missing dependencies and run again.")
        sys.exit(1)
    
    # Export model
    logger.info("Exporting model to ONNX...")
    export_result = export_model()
    if not export_result:
        logger.error("Model export failed. Check the error messages above.")
        sys.exit(1)
    
    # Verify export
    logger.info("Verifying exported model...")
    verify_result = verify_export()
    if not verify_result:
        logger.error("Model verification failed.")
        sys.exit(1)
    
    # Test model
    logger.info("Testing model...")
    test_result = test_model()
    if not test_result:
        logger.error("Model test failed.")
        sys.exit(1)
    
    logger.info("🎉 Setup completed successfully!")
    logger.info("You can now use the GoEmotions module for emotion analysis.")
    logger.info("Try running: python3 test_goemotions.py --create-sample")

if __name__ == "__main__":
    main()
