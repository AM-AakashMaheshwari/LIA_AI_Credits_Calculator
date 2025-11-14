from flask import Flask, request, jsonify
from flask_cors import CORS
import psycopg2
from psycopg2.extras import RealDictCursor
import math

app = Flask(__name__)
CORS(app)  # Enable CORS for local development

# PostgreSQL Database configuration - UPDATE THESE
DB_CONFIG = {
    'host': 'localhost',
    'database': 'usa_city_population',  # Change this
    'user': 'postgres',           # Change this
    'password': 'root',       # Change this
    'port': 5432
}

def get_db_connection():
    """Create database connection"""
    conn = psycopg2.connect(**DB_CONFIG)
    conn.cursor_factory = RealDictCursor
    return conn

def calculate_city_credits(population, services):
    """
    Calculate AI credits for a city based on population and selected services
    services: dict with keys 'inquiries', '311', 'billpay' (boolean values)
    """
    households = population / 2.5
    
    # Monthly call volumes
    monthly_inquiries = population * 0.0625 if services.get('inquiries') else 0
    monthly_311 = (population / 10000) * 125 if services.get('311') else 0
    monthly_billpay = households * 0.12 if services.get('billpay') else 0
    
    # Average call durations (minutes)
    inquiry_duration = 3.5
    duration_311 = 4.5
    billpay_duration = 2.5
    
    # Calculate total minutes
    inquiry_minutes = monthly_inquiries * inquiry_duration
    minutes_311 = monthly_311 * duration_311
    billpay_minutes = monthly_billpay * billpay_duration
    
    total_monthly_minutes = inquiry_minutes + minutes_311 + billpay_minutes
    total_monthly_calls = monthly_inquiries + monthly_311 + monthly_billpay
    
    # Convert to AI credits (1 minute = 4 credits)
    monthly_credits = math.ceil(total_monthly_minutes * 4) if total_monthly_minutes > 0 else 0
    annual_credits = monthly_credits * 12
    
    # Peak hour calculation
    daily_calls = total_monthly_calls / 22
    peak_hour_calls = daily_calls * 0.2
    avg_call_duration = total_monthly_minutes / total_monthly_calls if total_monthly_calls > 0 else 0
    peak_hour_minutes = peak_hour_calls * avg_call_duration
    peak_hour_credits = math.ceil(peak_hour_minutes * 4)
    
    # Determine tier
    if monthly_credits <= 10000:
        tier = 'Starter'
    elif monthly_credits <= 50000:
        tier = 'Professional'
    elif monthly_credits <= 150000:
        tier = 'Business'
    else:
        tier = 'Enterprise'
    
    # Service breakdown
    breakdown = {
        'inquiries': {
            'calls': round(monthly_inquiries),
            'minutes': round(inquiry_minutes),
            'credits': math.ceil(inquiry_minutes * 4)
        },
        '311': {
            'calls': round(monthly_311),
            'minutes': round(minutes_311),
            'credits': math.ceil(minutes_311 * 4)
        },
        'billpay': {
            'calls': round(monthly_billpay),
            'minutes': round(billpay_minutes),
            'credits': math.ceil(billpay_minutes * 4)
        }
    }
    
    return {
        'monthly_credits': monthly_credits,
        'annual_credits': annual_credits,
        'peak_hour_credits': peak_hour_credits,
        'monthly_calls': round(total_monthly_calls),
        'daily_calls': round(daily_calls),
        'peak_hour_calls': round(peak_hour_calls),
        'tier': tier,
        'breakdown': breakdown
    }

@app.route('/api/states', methods=['GET'])
def get_states():
    """Return list of all unique states"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT DISTINCT State 
            FROM cities 
            WHERE State IS NOT NULL AND State != ''
            ORDER BY State
        """)
        states = cur.fetchall()
        cur.close()
        conn.close()
        
        state_list = [state['state'] for state in states]
        
        return jsonify({'states': state_list})
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/cities-by-state', methods=['POST'])
def get_cities_by_state():
    """
    Fetch all cities in a state with automatic credit calculation
    Request body: {
        'state': 'CA',
        'services': {'inquiries': true, '311': true, 'billpay': false},
        'page': 1,
        'per_page': 500,
        'sort_by': 'GeographicArea',
        'sort_order': 'asc',
        'search': 'optional search term'
    }
    """
    try:
        data = request.get_json()
        state = data.get('state')
        services = data.get('services', {'inquiries': True, '311': True, 'billpay': True})
        page = data.get('page', 1)
        per_page = data.get('per_page', 500)
        sort_by = data.get('sort_by', 'GeographicArea')
        sort_order = data.get('sort_order', 'asc').upper()
        search_term = data.get('search', '')
        
        if not state:
            return jsonify({'error': 'State is required'}), 400
        
        # Validate sort_by to prevent SQL injection
        valid_columns = ['GeographicArea', 'State', 'Population']
        if sort_by not in valid_columns:
            sort_by = 'GeographicArea'
        
        if sort_order not in ['ASC', 'DESC']:
            sort_order = 'ASC'
        
        conn = get_db_connection()
        cur = conn.cursor()
        
        # Build WHERE clause
        where_clause = "State = %s"
        params = [state]
        
        # Add search filter if provided
        if search_term:
            where_clause += " AND GeographicArea ILIKE %s"
            params.append(f'%{search_term}%')
        
        # Get total count
        count_query = f"SELECT COUNT(*) as total FROM cities WHERE {where_clause}"
        cur.execute(count_query, params)
        total_cities = cur.fetchone()['total']
        
        # Calculate pagination
        total_pages = math.ceil(total_cities / per_page)
        offset = (page - 1) * per_page
        
        # Fetch cities with pagination
        query = f"""
            SELECT GeographicArea, State, Population
            FROM cities
            WHERE {where_clause}
            ORDER BY {sort_by} {sort_order}
            LIMIT %s OFFSET %s
        """
        
        cur.execute(query, params + [per_page, offset])
        cities = cur.fetchall()
        cur.close()
        conn.close()
        
        # Calculate credits for each city
        cities_with_credits = []
        for city in cities:
            population = city['population']
            calculation = calculate_city_credits(population, services)
            
            cities_with_credits.append({
                'city': city['geographicarea'],
                'state': city['state'],
                'population': population,
                'monthly_credits': calculation['monthly_credits'],
                'annual_credits': calculation['annual_credits'],
                'peak_hour_credits': calculation['peak_hour_credits'],
                'monthly_calls': calculation['monthly_calls'],
                'tier': calculation['tier'],
                'breakdown': calculation['breakdown']
            })
        
        # Calculate state totals
        total_monthly_credits = sum(c['monthly_credits'] for c in cities_with_credits)
        total_annual_credits = sum(c['annual_credits'] for c in cities_with_credits)
        total_monthly_calls = sum(c['monthly_calls'] for c in cities_with_credits)
        
        return jsonify({
            'cities': cities_with_credits,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total_cities': total_cities,
                'total_pages': total_pages
            },
            'totals': {
                'monthly_credits': total_monthly_credits,
                'annual_credits': total_annual_credits,
                'monthly_calls': total_monthly_calls
            },
            'services': services
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/state-summary', methods=['POST'])
def get_state_summary():
    """
    Get complete summary for a state (all cities, no pagination)
    Request body: {
        'state': 'CA',
        'services': {'inquiries': true, '311': true, 'billpay': false}
    }
    """
    try:
        data = request.get_json()
        state = data.get('state')
        services = data.get('services', {'inquiries': True, '311': True, 'billpay': True})
        
        if not state:
            return jsonify({'error': 'State is required'}), 400
        
        conn = get_db_connection()
        cur = conn.cursor()
        
        # Fetch all cities in state
        query = """
            SELECT GeographicArea, State, Population
            FROM cities
            WHERE State = %s
            ORDER BY Population DESC
        """
        
        cur.execute(query, (state,))
        cities = cur.fetchall()
        cur.close()
        conn.close()
        
        if not cities:
            return jsonify({'error': f'No cities found for state: {state}'}), 404
        
        # Calculate credits for each city
        cities_with_credits = []
        total_population = 0
        total_monthly_credits = 0
        total_annual_credits = 0
        total_monthly_calls = 0
        
        for city in cities:
            population = city['population']
            total_population += population
            
            calculation = calculate_city_credits(population, services)
            
            cities_with_credits.append({
                'city': city['geographicarea'],
                'population': population,
                'monthly_credits': calculation['monthly_credits'],
                'annual_credits': calculation['annual_credits'],
                'tier': calculation['tier']
            })
            
            total_monthly_credits += calculation['monthly_credits']
            total_annual_credits += calculation['annual_credits']
            total_monthly_calls += calculation['monthly_calls']
        
        return jsonify({
            'state': state,
            'total_cities': len(cities_with_credits),
            'total_population': total_population,
            'cities': cities_with_credits,
            'totals': {
                'monthly_credits': total_monthly_credits,
                'annual_credits': total_annual_credits,
                'monthly_calls': total_monthly_calls
            },
            'services': services
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) as count FROM cities")
        result = cur.fetchone()
        cur.close()
        conn.close()
        return jsonify({
            'status': 'healthy', 
            'database': 'connected',
            'total_cities': result['count']
        })
    except Exception as e:
        return jsonify({'status': 'unhealthy', 'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)