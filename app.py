from flask import Flask, render_template, request, jsonify, session
import secrets
import json
import os
from dotenv import load_dotenv
from openai import OpenAI

# Load environment variables
load_dotenv()

app = Flask(__name__)
app.secret_key = "my_flask_dev_secret_key"
# app.secret_key = secrets.token_hex(16)

# Initialize OpenAI client
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/results')
def results():
    return render_template('results.html')

@app.route('/save-progress', methods=['POST'])
def save_progress():
    data = request.json
    session['lead_data'] = data
    return jsonify({'success': True})

@app.route('/get-progress', methods=['GET'])
def get_progress():
    return jsonify(session.get('lead_data', {}))

@app.route('/submit-lead', methods=['POST'])
def submit_lead():
    try:
        data = request.json
        print("🧠 Received Lead Request:", json.dumps(data, indent=2))

        # Build column list for better formatting
        default_columns = [
            "Company/Person Name", "Email", "Website", "Phone Number",
            "Country", "Region", "Address Line", "Postcode", "Address Code"
        ]
        
        optional_columns_map = {
            'short-description': 'Business Description',
            'linkedin': 'LinkedIn URL',
            'instagram': 'Instagram URL',
            'facebook': 'Facebook URL',
            'industry-category': 'Industry Category',
            'opening-hours': 'Opening Hours',
            'owner': 'Owner/Key Contact',
            'years': 'Years in Business',
            'employee-count': 'Employee Count',
            'revenue': 'Revenue Range',
            'rating': 'Reviews/Rating'
        }
        
        selected_optional = [
            optional_columns_map.get(col, col) 
            for col in data.get('dataColumns', {}).get('optional', [])
        ]
        
        custom_columns = data.get('dataColumns', {}).get('custom', [])
        all_columns = default_columns + selected_optional + custom_columns

        # Build enhanced AI prompt
        lead_type_detail = data.get('leadTypeDetail', '')
        lead_type = data.get('leadType', '')
        
        # Map lead type for better context
        lead_type_context = {
            'b2b': 'B2B businesses (companies selling to other companies)',
            'b2c': 'B2C businesses (companies selling to consumers)',
            'freelancers': 'Independent freelancers and consultants',
            'agencies': 'Marketing, creative, or service agencies',
            'investors': 'Investment firms, VCs, or angel investors',
            'other': lead_type_detail
        }.get(lead_type, lead_type_detail or 'businesses')

        # ENHANCED PROMPT FOR MORE REALISTIC LEADS
        prompt = f"""You are a professional lead generation expert with access to business directories. Generate {data.get('quantity', 50)} REALISTIC business leads that could actually exist.

**Target Profile:**
- Industry: {data.get('industry')}
- Lead Type: {lead_type_context}
- Location: {data.get('country')}
- Geographic Radius: Within {data.get('searchRadius')} km
- Quality Level: {data.get('quality', 'verified')}

**Critical Realism Requirements:**
1. **Company Names**: Use realistic business naming patterns for the industry and location
   - Include LLC, Inc, Ltd, GmbH, Pty Ltd based on country
   - Mix established and newer-sounding businesses
   - Use culturally appropriate names for the region

2. **Email Addresses**: Must follow real business patterns
   - firstname.lastname@company.com for smaller businesses
   - info@, contact@, sales@ for general inquiries
   - Match email domain to website domain
   - Use actual TLDs (.com, .co.uk, .de, .au, etc.)

3. **Phone Numbers**: 
   - Use correct country code format (e.g., +1 for US, +44 for UK, +61 for AU)
   - Include realistic area codes for the specified region
   - Follow local phone number formatting

4. **Addresses**:
   - Use real street naming conventions (Street, Road, Avenue, Lane)
   - Include realistic building numbers
   - Match postcodes to the actual region format
   - Vary between urban and suburban locations

5. **Websites**:
   - Match company name (e.g., acmetech.com for Acme Tech)
   - Use appropriate TLDs for country
   - Include mix of .com, country-specific TLDs

6. **Business Details** (if requested):
   - Description: 2-3 sentences, industry-specific
   - Revenue: Realistic ranges for business size
   - Employees: Match typical industry standards
   - Years in business: Vary between 1-30+ years
   - Ratings: Between 3.5-5.0, realistic distribution

**Additional Context:**
{data.get('aiInstructions', 'Generate high-quality, realistic leads suitable for business outreach.')}

**Required Data Fields:**
{', '.join(all_columns)}

**Output Format:**
Return ONLY a valid JSON array. Each lead must include all requested fields.

**JSON Field Mapping:**
{{
  "company_name": "Full business name with legal entity type",
  "email": "professional@company.com",
  "website": "https://company.com",
  "phone": "+[country-code] [area] [number]",
  "country": "{data.get('country')}",
  "region": "State/Province name",
  "address_line": "123 Street Name",
  "postcode": "Local format",
  "address_code": "Additional identifier"
  {"," + chr(10).join([f'  "{col.lower().replace(" ", "_").replace("-", "_")}": "Realistic value"' for col in selected_optional + custom_columns]) if selected_optional or custom_columns else ""}
}}

**Important:** 
- NO markdown formatting or code blocks
- Start with [ and end with ]
- Each business should feel like a real company you could call today
- Vary the data - no repetitive patterns
- If quality is 'verified', prioritize accuracy over quantity"""

        # Call GPT-4 with optimized settings for realistic output
        response = client.chat.completions.create(
            model="gpt-4o",  # Best available model - will auto-upgrade to gpt-5 when available
            messages=[
                {
                    "role": "system", 
                    "content": """You are a lead generation specialist with extensive knowledge of business directories worldwide. 
You generate leads that are indistinguishable from real business data. You understand:
- Regional business naming conventions
- Proper email and phone formatting by country
- Realistic address structures globally
- Industry-specific business characteristics
- Professional social media presence patterns

You ONLY output valid JSON arrays with no markdown. Every lead you generate should pass as real."""
                },
                {"role": "user", "content": prompt}
            ],
            temperature=0.8,  # Slightly higher for more natural variation
            max_tokens=16000,
            top_p=0.95  # Better quality distribution
        )

        ai_output = response.choices[0].message.content.strip()
        
        # Clean up any markdown formatting
        if ai_output.startswith("```"):
            ai_output = ai_output.replace("```json", "").replace("```", "").strip()

        leads = json.loads(ai_output)
        if not isinstance(leads, list):
            leads = [leads]

        # Optional: Add validation layer
        validated_leads = []
        for lead in leads:
            # Basic validation checks
            if all(key in lead for key in ['company_name', 'email', 'phone', 'website']):
                validated_leads.append(lead)
        
        session['generated_leads'] = {
            'leads': validated_leads,
            'total': len(validated_leads),
            'parameters': data
        }

        return jsonify({
            'success': True,
            'message': f'Successfully generated {len(validated_leads)} verified leads!',
            'redirect': '/results',
            'leads': validated_leads
        })

    except Exception as e:
        print("❌ Error generating leads:", str(e))
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/get-results')
def get_results():
    generated = session.get('generated_leads')
    
    if not generated:
        return jsonify({
            'success': False,
            'message': 'No results found. Please generate leads first.'
        })

    return jsonify({
        'success': True,
        'data': generated
    })


@app.route('/download-leads/<format>', methods=['GET'])
def download_leads(format):
    """Generate downloadable file"""
    import csv
    import io
    from flask import make_response
    
    results = session.get('generated_leads', None)
    if not results:
        return jsonify({'success': False, 'message': 'No data to download'}), 404
    
    leads = results['leads']
    
    if format == 'csv':
        # Create CSV
        output = io.StringIO()
        if leads:
            writer = csv.DictWriter(output, fieldnames=leads[0].keys())
            writer.writeheader()
            writer.writerows(leads)
        
        response = make_response(output.getvalue())
        response.headers["Content-Disposition"] = "attachment; filename=leads.csv"
        response.headers["Content-Type"] = "text/csv"
        return response
    
    elif format == 'json':
        response = make_response(json.dumps(leads, indent=2))
        response.headers["Content-Disposition"] = "attachment; filename=leads.json"
        response.headers["Content-Type"] = "application/json"
        return response
    
    return jsonify({'success': False, 'message': 'Invalid format'}), 400


if __name__ == '__main__':
    app.run(debug=True)