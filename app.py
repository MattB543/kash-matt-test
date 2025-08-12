# app.py - Fixed version that works with kash
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from typing import List
import tempfile
import shutil
from pathlib import Path
import uuid
import os

# Set up a workspace directory before importing kash
os.environ['KASH_WORKSPACE'] = './report_workspaces/default'

# Import kash components more carefully
try:
    # Try to import the kash actions
    from kash.model import Item, ItemType, Format, ActionInput, ActionResult
    from kash.actions.core.combine_docs import combine_docs
    from kash.actions.core.strip_html import strip_html
    
    # Try to import optional actions (may fail if dependencies missing)
    try:
        from kash.actions.core.markdownify_html import markdownify_html
        from kash.actions.core.readability import readability
        HAS_READABILITY = True
    except ImportError:
        HAS_READABILITY = False
        print("⚠️ Readability/markdownify not available - will use simple cleaning")
    
    try:
        from kash.actions.core.summarize_as_bullets import summarize_as_bullets
        HAS_SUMMARY = True
    except ImportError:
        HAS_SUMMARY = False
        print("⚠️ Summary feature not available - need LLM API keys")
    
    try:
        from kash.actions.core.render_as_html import render_as_html
        HAS_RENDER = True
    except ImportError:
        HAS_RENDER = False
        print("⚠️ HTML rendering not available - will use simple HTML")
        
    KASH_AVAILABLE = True
except ImportError as e:
    print(f"⚠️ Kash not fully available: {e}")
    KASH_AVAILABLE = False

app = FastAPI(title="Research Report Combiner")

# Create workspace directory
WORKSPACE_DIR = Path("./report_workspaces")
WORKSPACE_DIR.mkdir(exist_ok=True)

# HTML form (same as before but with status indicator)
HTML_FORM = """
<!DOCTYPE html>
<html>
<head>
    <title>Research Report Combiner</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            max-width: 800px;
            margin: 50px auto;
            padding: 20px;
            background: #fffef9;
            min-height: 100vh;
        }
        .container {
            background: #fffffb;
            padding: 40px;
            border-radius: 15px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
        }
        h1 {
            color: #333;
            margin-bottom: 30px;
        }
        .status {
            padding: 10px;
            border-radius: 5px;
            margin-bottom: 20px;
            font-size: 14px;
        }
        .status.success {
            background: #d4edda;
            color: #155724;
            border: 1px solid #c3e6cb;
        }
        .status.warning {
            background: #fff3cd;
            color: #856404;
            border: 1px solid #ffeeba;
        }
        .upload-area {
            border: 2px dashed #e8e6e0;
            border-radius: 10px;
            padding: 40px;
            text-align: center;
            margin-bottom: 30px;
            background: #fefdf8;
        }
        input[type="file"] {
            margin: 20px 0;
        }
        button {
            background: #f8f6f0;
            color: #333;
            border: 2px solid #e8e6e0;
            padding: 12px 30px;
            border-radius: 25px;
            font-size: 16px;
            cursor: pointer;
            transition: transform 0.2s;
        }
        button:hover {
            transform: scale(1.05);
        }
        .features {
            margin-top: 30px;
            padding-top: 30px;
            border-top: 1px solid #eee;
        }
        .feature {
            margin: 15px 0;
            padding-left: 25px;
            position: relative;
        }
        .feature:before {
            content: "✓";
            position: absolute;
            left: 0;
            color: #667eea;
            font-weight: bold;
        }
        .hidden {
            display: none;
        }   
        .submit-button {
            margin: auto;
            }
    </style>
</head>
<body>
    <div class="container">
        <h1>🔬 Deeper Research</h1>
        <p>Upload your research reports from OpenAI, Anthropic, and Google to create a unified report.</p>
        
        <!-- Status indicator -->
        <div class="status STATUS_CLASS">
            STATUS_MESSAGE
        </div>
        
        <form id="upload-form" action="/combine" method="post" enctype="multipart/form-data">
            <div class="upload-area">
                <p>📁 Select 2-3 research reports</p>
                <input type="file" name="files" multiple accept=".pdf,.html,.md,.txt" required>
                <p style="color: #666; font-size: 14px;">Supported formats: HTML, Markdown, Text</p>
            </div>
            
            
            <button type="submit" id="submit-btn" class="submit-button">Combine Reports</button>
        </form>
        <script>
        (function(){
          const form = document.getElementById('upload-form');
          const btn = document.getElementById('submit-btn');
          if (form && btn) {
            form.addEventListener('submit', function(){
              btn.disabled = true;
              btn.textContent = 'Processing...';
            });
          }
        })();
        </script>
    </div>
</body>
</html>
"""

def get_status_html():
    """Generate the HTML with current status"""
    if not KASH_AVAILABLE:
        status_class = "warning"
        status_msg = "⚠️ Running in basic mode - kash not fully loaded"
    else:
        status_class = "hidden" 
        status_msg = ""
    
    html = HTML_FORM
    html = html.replace("STATUS_CLASS", status_class)
    html = html.replace("STATUS_MESSAGE", status_msg)
    
    # Feature availability
    html = html.replace("CLEAN_STATUS", "✅" if HAS_READABILITY else "⚠️")
    html = html.replace("SUMMARY_FEATURE", "✅" if HAS_SUMMARY else "⚠️")
    html = html.replace("RENDER_STATUS", "✅" if HAS_RENDER else "⚠️")
    html = html.replace("SUMMARY_DISABLED", "" if HAS_SUMMARY else "disabled")
    html = html.replace("SUMMARY_STATUS", "" if HAS_SUMMARY else "(requires API keys)")
    
    return html

@app.get("/", response_class=HTMLResponse)
async def home():
    """Serve the upload form with status"""
    return get_status_html()

def simple_combine_html(contents: List[str], titles: List[str]) -> str:
    """Simple HTML combination without kash"""
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>Combined Research Report</title>
        <style>
            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
                line-height: 1.6;
                color: #333;
                max-width: 900px;
                margin: 0 auto;
                padding: 40px 20px;
            }
            h1 { color: #2c3e50; border-bottom: 3px solid #667eea; padding-bottom: 10px; }
            h2 { color: #34495e; margin-top: 30px; }
            .source-report {
                background: #fefdf8;
                border-left: 4px solid #d4d2c8;
                padding: 20px;
                margin: 20px 0;
            }
            hr { border: none; border-top: 2px solid #ecf0f1; margin: 40px 0; }
        </style>
    </head>
    <body>
        <h1>Combined Research Report</h1>
    """
    
    for i, (title, content) in enumerate(zip(titles, contents), 1):
        html += f"""
        <h2>Report {i}: {title}</h2>
        <div class="source-report">
            {content}
        </div>
        <hr>
        """
    
    html += "</body></html>"
    return html

@app.post("/combine")
async def combine_reports(files: List[UploadFile] = File(...)):
    """Process and combine uploaded research reports"""
    
    if len(files) < 2 or len(files) > 3:
        raise HTTPException(status_code=400, detail="Please upload 2-3 files")
    
    # Create a unique workspace for this request
    session_id = str(uuid.uuid4())
    workspace_path = WORKSPACE_DIR / session_id
    workspace_path.mkdir(exist_ok=True)
    
    try:
        if KASH_AVAILABLE:
            # Use kash to process
            items = []
            
            for idx, file in enumerate(files):
                # Save uploaded file
                file_path = workspace_path / file.filename
                content = await file.read()
                file_path.write_bytes(content)
                
                # Create kash Item
                # Detect format
                if file.filename.endswith('.html'):
                    fmt = Format.html
                elif file.filename.endswith('.md'):
                    fmt = Format.markdown
                else:
                    fmt = Format.text
                
                # Read the content as string
                try:
                    body = content.decode('utf-8')
                except:
                    body = content.decode('utf-8', errors='ignore')
                
                item = Item(
                    type=ItemType.resource,
                    format=fmt,
                    title=f"Report {idx+1}: {file.filename}",
                    body=body,
                    original_filename=file.filename
                )
                
                # Clean HTML if available and needed
                if HAS_READABILITY and fmt == Format.html:
                    try:
                        # Try to clean with readability
                        item = strip_html(item)
                    except Exception as e:
                        print(f"Could not clean HTML: {e}")
                
                items.append(item)
            
            # Combine the documents using kash
            action_input = ActionInput(items=items)
            try:
                # First, intelligently merge by headings
                try:
                    from kash.actions.core.combine_by_headings import combine_by_headings
                    print("[combine] Starting intelligent merge by headings…")
                    merged_result = combine_by_headings(action_input)
                    combined_item = merged_result.items[0]
                    print("[combine] Intelligent merge complete. Output chars:", len(combined_item.body or ""))
                except Exception as e:
                    print(f"[combine] combine_by_headings failed: {e}. Falling back to simple combine_docs.")
                    combine_result = combine_docs(action_input, class_name="source-report")
                    combined_item = combine_result.items[0]
                    print("[combine] Simple combine_docs complete. Output chars:", len(combined_item.body or ""))
                
                # Try to render as nice HTML if available
                if HAS_RENDER:
                    try:
                        print("[render] Rendering HTML…")
                        html_result = render_as_html(ActionInput(items=[combined_item]))
                        final_html = html_result.items[0].body
                        print("[render] Render complete. HTML chars:", len(final_html or ""))
                    except:
                        # Fallback to simple HTML
                        print("[render] Render failed. Falling back to simple HTML wrapper.")
                        final_html = f"<html><body><pre>{combined_item.body}</pre></body></html>"
                else:
                    # Simple HTML wrapper
                    print("[render] HAS_RENDER not available. Using simple HTML wrapper.")
                    final_html = f"""
                    <html>
                    <head><title>Combined Report</title></head>
                    <body style="font-family: sans-serif; max-width: 900px; margin: 0 auto; padding: 20px;">
                    <h1>Combined Report</h1>
                    <div>{combined_item.body.replace(chr(10), '<br>')}</div>
                    </body>
                    </html>
                    """
                    
            except Exception as e:
                print(f"Kash combine failed: {e}, using simple combine")
                # Fallback to simple combination
                contents = [item.body for item in items]
                titles = [item.title for item in items]
                final_html = simple_combine_html(contents, titles)
            
        else:
            # Fallback: Simple processing without kash
            contents = []
            titles = []
            
            for file in files:
                content = await file.read()
                try:
                    text = content.decode('utf-8')
                except:
                    text = content.decode('utf-8', errors='ignore')
                    
                contents.append(text)
                titles.append(file.filename)
            
            final_html = simple_combine_html(contents, titles)
        
        # Save the result
        output_path = workspace_path / "combined_report.html"
        print("[io] Writing combined_report.html to:", output_path)
        output_path.write_text(final_html, encoding='utf-8')
        
        # Return the file for download
        return FileResponse(
            output_path,
            media_type="text/html",
            filename="combined_report.html"
        )
        
    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    finally:
        # Optional: Clean up workspace after some time
        # (In production, use a background task or scheduled cleanup)
        pass

if __name__ == "__main__":
    import uvicorn
    print("🚀 Starting server at http://localhost:8000")
    print(f"📦 Kash available: {KASH_AVAILABLE}")
    if KASH_AVAILABLE:
        print(f"  - Readability: {HAS_READABILITY}")
        print(f"  - Summary: {HAS_SUMMARY}")
        print(f"  - HTML Render: {HAS_RENDER}")
    uvicorn.run(app, host="0.0.0.0", port=8000)