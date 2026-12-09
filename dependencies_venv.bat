@echo off
title Installation corrigee - Chatbot IA
color 0A

echo =====================================================
echo      INSTALLATION CORRIGEE DES DEPENDANCES
echo =====================================================
echo.

cd /d "%~dp0"

echo Dossier courant :
echo %CD%
echo.

echo [1/9] Verification de Python...
python --version >nul 2>&1
IF ERRORLEVEL 1 (
    echo ERREUR : Python n'est pas installe ou n'est pas ajoute au PATH.
    echo Installez Python 3.10 ou 3.11 puis relancez ce fichier.
    pause
    exit /b 1
)
python --version
echo.

echo [2/9] Creation de venv si necessaire...
IF EXIST "venv\Scripts\activate.bat" (
    echo venv existe deja.
) ELSE (
    python -m venv venv
    IF ERRORLEVEL 1 (
        echo ERREUR : Impossible de creer venv.
        pause
        exit /b 1
    )
)
echo.

echo [3/9] Activation de venv...
call venv\Scripts\activate.bat
IF ERRORLEVEL 1 (
    echo ERREUR : Impossible d'activer venv.
    pause
    exit /b 1
)
echo.

echo [4/9] Mise a jour de pip...
python -m pip install --upgrade pip setuptools wheel
IF ERRORLEVEL 1 (
    echo ERREUR : Probleme pendant la mise a jour de pip.
    pause
    exit /b 1
)
echo.

echo [5/9] Creation du fichier requirements_core_corrige.txt...
> requirements_core_corrige.txt (
    echo --extra-index-url https://download.pytorch.org/whl/cpu
    echo.
    echo Flask==3.1.3
    echo python-dotenv==1.2.2
    echo requests==2.33.1
    echo openai==2.24.0
    echo langchain==1.2.10
    echo langchain-core==1.2.16
    echo langgraph==1.0.10
    echo langgraph-checkpoint==4.0.1
    echo langgraph-prebuilt==1.0.8
    echo langsmith==0.7.9
    echo qdrant-client==1.17.1
    echo sentence-transformers==5.2.3
    echo transformers==4.55.4
    echo tokenizers==0.21.4
    echo huggingface_hub==0.36.2
    echo torch==2.1.2+cpu
    echo accelerate==1.13.0
    echo safetensors==0.7.0
    echo sentencepiece==0.2.1
    echo llama_cpp_python==0.3.19
    echo numpy==1.26.4
    echo pandas==2.3.3
    echo scikit-learn==1.7.2
    echo scipy==1.15.3
    echo pypdf==6.7.4
    echo PyMuPDF==1.27.2.3
    echo pdfplumber==0.11.9
    echo pdfminer.six==20251230
    echo python-docx==1.2.0
    echo openpyxl==3.1.5
    echo pillow==12.1.1
    echo opencv-python==4.6.0.66
    echo opencv-contrib-python==4.6.0.66
    echo pytesseract==0.3.13
    echo beautifulsoup4==4.14.3
    echo lxml==6.0.3
    echo nltk==3.9.4
    echo RapidFuzz==3.14.3
    echo tqdm==4.67.3
    echo PyYAML==6.0.2
    echo rich==14.3.3
)
echo Fichier requirements_core_corrige.txt cree.
echo.

echo [6/9] Installation des dependances principales...
pip install -r requirements_core_corrige.txt
IF ERRORLEVEL 1 (
    echo.
    echo ERREUR : Installation des dependances principales echouee.
    echo Verifiez le message d'erreur ci-dessus.
    pause
    exit /b 1
)
echo.

echo [7/9] Installation optionnelle de PaddleOCR sans casser PyMuPDF...
echo Cette etape evite le conflit PaddleOCR / PyMuPDF.
pip install paddlepaddle==2.6.2
IF ERRORLEVEL 1 (
    echo ATTENTION : paddlepaddle n'a pas ete installe.
)

pip install paddleocr==2.7.0.3 --no-deps
IF ERRORLEVEL 1 (
    echo ATTENTION : paddleocr n'a pas ete installe.
    echo Le projet peut quand meme marcher si la partie OCR PaddleOCR n'est pas utilisee.
)
echo.

echo [8/9] Installation de dependances OCR utiles...
pip install shapely scikit-image imgaug pyclipper lmdb visualdl premailer attrdict
IF ERRORLEVEL 1 (
    echo ATTENTION : Certaines dependances OCR optionnelles n'ont pas ete installees.
)
echo.

echo [9/9] Verification rapide...
python -c "import flask, torch, transformers, sentence_transformers, qdrant_client; print('OK : dependances principales installees')"
IF ERRORLEVEL 1 (
    echo ERREUR : Verification des dependances principales echouee.
    pause
    exit /b 1
)

echo.
echo Verification PaddleOCR optionnelle :
python -c "import paddleocr; print('OK : paddleocr disponible')" 2>nul
IF ERRORLEVEL 1 (
    echo PaddleOCR non verifie. Ce n'est pas bloquant pour le chatbot principal.
)

echo.
echo =====================================================
echo INSTALLATION TERMINEE
echo =====================================================
echo.
echo Pour lancer le projet :
echo venv\Scripts\activate
echo python app.py
echo.
pause
