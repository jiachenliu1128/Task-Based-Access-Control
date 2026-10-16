"""One model call proposes SQL; the model never executes it directly."""
import json
import os
import urllib.request

# Defaults match the course labs. Environment variables can override them below.
DEFAULT_BASE_URL = 'https://llm.jetstream-cloud.org/gpt-oss-120b/v1/'
DEFAULT_MODEL = 'gpt-oss-120b'


def propose_sql(prompt, schema):
    """Send a question and table definitions to Jetstream; return untrusted SQL text."""
    # The system message supplies schema, not database rows. The user message is
    # the CLI question. These instructions guide generation; they do not enforce safety.
    body = dict(model=os.getenv('JETSTREAM_MODEL', DEFAULT_MODEL), 
                temperature=0,
                max_tokens=2048, 
                messages=[
                    dict(role='system', content=(
                        'Translate the user request into a single SQLite SELECT query. '
                        'Return only SQL, without explanation or markdown. Do not modify data. '
                        'Use only the following database schema:\n' + schema)),
                    dict(role='user', content=prompt)
                    ])
    
    # temperature=0 reduces variation but does not guarantee identical model output.
    # max_tokens limits generated output; reasoning may consume part of this budget.
    headers = {'Content-Type': 'application/json'}
    
    # This targets Jetstream, not the OpenAI API. No key is required by default.
    if os.getenv('JETSTREAM_API_KEY'):
        headers['Authorization'] = 'Bearer ' + os.environ['JETSTREAM_API_KEY']
        
    # Encode the Python dictionary as JSON for the chat/completions HTTP endpoint.
    # urllib is part of Python, so no model SDK is required.
    request = urllib.request.Request(
        os.getenv('JETSTREAM_BASE_URL', DEFAULT_BASE_URL).rstrip('/') + '/chat/completions',
        data=json.dumps(body).encode(), headers=headers)
    
    # This is one model call. No tool loop, SQL execution, or answer summarization
    # happens here. HTTP/network errors propagate to the CLI or evaluation runner.
    with urllib.request.urlopen(request, timeout=120) as response:
        message = json.load(response)['choices'][0]['message']
        
    # Read the first assistant response. Some models wrap SQL in Markdown fences;
    # remove that wrapper only. The executor must still validate the resulting text.
    sql = (message.get('content') or '').strip()
    if sql.startswith('```') and sql.endswith('```'):
        sql = '\n'.join(sql.splitlines()[1:-1]).strip()
    if not sql:
        raise ValueError('Model returned no SQL; try increasing max_tokens')
    return sql
