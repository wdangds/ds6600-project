import numpy as np
import pandas as pd
import os
import psycopg
import textwrap
from sqlalchemy import create_engine, text

import plotly.express as px
import plotly.figure_factory as ff
import plotly.graph_objects as go

import dash
from dash import dcc, html, Dash
from dash.dependencies import Input, Output
import dash_bootstrap_components as dbc

from activity_overview import build_activity_overview

# Connect to our deployed Neon DB
NEON_DATABASE_URL_POOLED = os.getenv('NEON_DATABASE_URL_POOLED')
NEON_DATABASE_URL_POOLED = NEON_DATABASE_URL_POOLED.replace('postgresql://', 'postgresql+psycopg://')
engine = create_engine(NEON_DATABASE_URL_POOLED, pool_pre_ping=True)

# Create features we will need (using SQL) that won't change depending on what the user does
myquery = '''
SELECT 
    bioguide_id,
    full_name,
    state,
    district,
    party
FROM members
'''
dropdown_df = pd.read_sql_query(myquery, con=engine)
display_names = [n + ' (' + p + ', ' + s + '-' + str(d) + ')' for n, s, d, p in 
                    zip(dropdown_df['full_name'],
                        dropdown_df['state'],
                        dropdown_df['district'],
                        dropdown_df['party'])]
display_names = [x.replace('.0', '').replace('-nan','') for x in display_names]
dropdown_options = [{'label': y, 'value': x} for x, y in 
                     zip(dropdown_df['bioguide_id'], display_names)]



# Add a custom style sheet to control how the dashboard looks
external_stylesheets = [dbc.themes.SOLAR]

# Define the Dash app as a Python variable
app = Dash(__name__, external_stylesheets=external_stylesheets)
server = app.server 

# Populate the Dashboard's layout
app.layout = html.Div(
    [
        html.H1('Know Your Representatives in Congress!'),
        dcc.Dropdown(id = 'dropdown', options=dropdown_options, value='M001239'),
        dcc.Tabs(
            [
                dcc.Tab(label = 'Contact and Bio Info', children = [
                    html.Div([html.Img(id = 'bioimage')], style={'width': '20%', 'float':'left'}),
                    html.Div([html.Div(id = 'biotable')], style={'width': '80%', 'float':'right'})
                    ]),
                dcc.Tab(label = 'Activity Overview', children = [
                    dcc.Loading(
                        html.Div([
                            html.Div(id='activity_metrics'),
                            dbc.Row([
                                dbc.Col(
                                    dcc.Graph(id='legislative_funnel'),
                                    xs=12,
                                    lg=6
                                ),
                                dbc.Col(
                                    dcc.Graph(id='peer_comparison'),
                                    xs=12,
                                    lg=6
                                )
                            ]),
                            dbc.Row([
                                dbc.Col(
                                    html.Div(id='committee_overview'),
                                    xs=12,
                                    lg=6
                                ),
                                dbc.Col(
                                    dcc.Graph(id='bill_topics'),
                                    xs=12,
                                    lg=6
                                )
                            ]),
                            dbc.Row([
                                dbc.Col(
                                    dcc.Graph(id='voting_relationships'),
                                    xs=12,
                                    lg=6
                                ),
                                dbc.Col(
                                    dcc.Graph(id='spending_detail'),
                                    xs=12,
                                    lg=6
                                )
                            ]),
                            dcc.Graph(id='career_timeline')
                        ], style={'padding': '1rem'})
                    )
                    ]),
                dcc.Tab(label = 'How They Vote', children = [
                    dcc.Graph(id = 'vote_scatter')
                    ]),
                dcc.Tab(label = 'Who Spends Money On Them?', children = [
                    dcc.Graph(id='expenditure_pie')
                    ]),
                dcc.Tab(label = 'What Bills Do They Sponsor?', children = [
                    dcc.Loading(dcc.Graph(id='bills_timeline'))
                    ])
                ]
            )
        ]
    )

# Define the callbacks: functions that map a user's action to a result on the dashboard

@app.callback(
    [
        Output('activity_metrics', 'children'),
        Output('legislative_funnel', 'figure'),
        Output('peer_comparison', 'figure'),
        Output('committee_overview', 'children'),
        Output('bill_topics', 'figure'),
        Output('voting_relationships', 'figure'),
        Output('spending_detail', 'figure'),
        Output('career_timeline', 'figure')
    ],
    [Input('dropdown', 'value')]
)
def activity_overview(b):
    return build_activity_overview(engine, b)

@app.callback([Output(component_id = 'bioimage', component_property = 'src')], 
              [Input(component_id = 'dropdown', component_property = 'value')])

def get_image(b):
    myquery = f'''
        SELECT image
        FROM members
        WHERE bioguide_id = '{b}'
    '''
    image_url = pd.read_sql_query(myquery, con=engine)['image'][0]
    return [image_url]

@app.callback([Output(component_id = 'vote_scatter', component_property = 'figure')], 
              [Input(component_id = 'dropdown', component_property = 'value')])

def make_scatterplot(b):
    myquery = f'''
        SELECT c.bioguide_id, vc.agree, m.left_right_ideology, m.party, m.state, m.district, m.full_name
        FROM vote_compare vc
        INNER JOIN crosswalk c 
            ON vc.icpsr_comparison_member = c.icpsr
        INNER JOIN members m
            ON c.bioguide_id = m.bioguide_id
        WHERE vc.icpsr_member = (SELECT icpsr
                              FROM crosswalk
                              WHERE bioguide_id='{b}'
                              LIMIT 1)        
    '''
    scatter_data = pd.read_sql_query(myquery, con=engine)
    fig = px.scatter(scatter_data,
                     x = 'left_right_ideology',
                     y = 'agree',
                     hover_name = 'full_name',
                     hover_data = ['state', 'district', 'party'],
                     color = 'party',
                     color_discrete_map = {'Democratic': 'blue', 'Republican':'Red'})
    return [fig]

@app.callback([Output(component_id = 'biotable', component_property = 'children')], 
              [Input(component_id = 'dropdown', component_property = 'value')])

def biotable(b):
    myquery = f'''
        SELECT *
        FROM members
        WHERE bioguide_id='{b}'
    '''
    biodata = pd.read_sql_query(myquery, con=engine)
    biodata = biodata.drop(['bioguide_id', 'image'], axis=1)
    biodata = biodata.T.reset_index()
    biodata.columns = ['','']
    mytable = dbc.Table.from_dataframe(biodata, striped=True, bordered=True, hover=True)
    return [mytable]

@app.callback([Output(component_id = 'expenditure_pie', component_property = 'figure')], 
              [Input(component_id = 'dropdown', component_property = 'value')])

def pie_expenditure(b):
    myquery = f'''
        SELECT e.support_oppose_indicator, SUM(e.expenditure_amount) AS amount
        FROM expenditures e
        INNER JOIN crosswalk c
        ON e.fec_id = c.fec_id
        WHERE c.bioguide_id = '{b}'
        GROUP BY support_oppose_indicator
    '''
    expenditure_data = pd.read_sql_query(myquery, con=engine)
    expenditure_data['support_oppose_indicator'] = expenditure_data['support_oppose_indicator'].replace({'S': 'Support', 'O':'Oppose'})
    fig = px.pie(expenditure_data, names='support_oppose_indicator', values='amount')
    return [fig]

@app.callback([Output(component_id = 'bills_timeline', component_property = 'figure')],
              [Input(component_id = 'dropdown', component_property = 'value')])

def bills_timeline(b):
    myquery = text('''
        SELECT DISTINCT
            actiondate,
            actiondesc,
            bill_type,
            bill_number,
            bill_title
        FROM bills
        WHERE bioguide_id = :bioguide_id
        ORDER BY actiondate
    ''')
    bill_data = pd.read_sql_query(
        myquery,
        con=engine,
        params={'bioguide_id': b}
    )
    member_name = dropdown_df.loc[
        dropdown_df['bioguide_id'] == b, 'full_name'
    ].iloc[0]

    if bill_data.empty:
        fig = go.Figure()
        fig.add_annotation(
            text=f'No sponsored legislation is available for {member_name}.',
            x=0.5,
            y=0.5,
            xref='paper',
            yref='paper',
            showarrow=False,
            font={'size': 18}
        )
        fig.update_layout(
            title=f'{member_name}: Sponsored Legislation',
            template='plotly_dark',
            xaxis={'visible': False},
            yaxis={'visible': False}
        )
        return [fig]

    stage_map = {
        'Introduced in House': 'Introduced',
        'Introduced in Senate': 'Introduced',
        'Reported to House': 'Reported by committee',
        'Reported to Senate': 'Reported by committee',
        'Passed House': 'Passed chamber',
        'Passed Senate': 'Passed chamber',
        'House agreed to Senate amendment': 'Resolved differences',
        'Public Law': 'Became law'
    }
    type_map = {
        'HR': 'House bill',
        'S': 'Senate bill',
        'HRES': 'House resolution',
        'SRES': 'Senate resolution',
        'HJRES': 'House joint resolution',
        'SJRES': 'Senate joint resolution',
        'HCONRES': 'House concurrent resolution',
        'SCONRES': 'Senate concurrent resolution'
    }
    bill_prefix = {
        'HR': 'H.R.',
        'S': 'S.',
        'HRES': 'H.Res.',
        'SRES': 'S.Res.',
        'HJRES': 'H.J.Res.',
        'SJRES': 'S.J.Res.',
        'HCONRES': 'H.Con.Res.',
        'SCONRES': 'S.Con.Res.'
    }

    bill_data['actiondate'] = pd.to_datetime(bill_data['actiondate'])
    bill_data['stage'] = bill_data['actiondesc'].map(stage_map).fillna('Other action')
    bill_data['measure_type'] = bill_data['bill_type'].map(type_map).fillna(bill_data['bill_type'])
    bill_data['bill'] = (
        bill_data['bill_type'].map(bill_prefix).fillna(bill_data['bill_type'])
        + ' '
        + bill_data['bill_number'].astype(str)
    )
    bill_data['wrapped_title'] = bill_data['bill_title'].fillna('').map(
        lambda title: '<br>'.join(textwrap.wrap(title, width=65))
    )

    stage_order = [
        'Became law',
        'Resolved differences',
        'Passed chamber',
        'Reported by committee',
        'Introduced',
        'Other action'
    ]
    fig = px.scatter(
        bill_data,
        x='actiondate',
        y='stage',
        color='measure_type',
        category_orders={'stage': stage_order},
        custom_data=['bill', 'wrapped_title', 'actiondesc'],
        title=(
            'Sponsored legislation'
            f'<br><sup>{member_name}: {len(bill_data)} measures</sup>'
        ),
        labels={
            'actiondate': 'Latest action date',
            'stage': 'Latest legislative stage',
            'measure_type': 'Measure type'
        },
        template='plotly_dark'
    )
    fig.update_traces(
        marker={'size': 13, 'opacity': 0.85},
        hovertemplate=(
            '<b>%{customdata[0]}</b><br>'
            '%{customdata[1]}<br><br>'
            'Latest action: %{customdata[2]}<br>'
            'Date: %{x|%B %d, %Y}'
            '<extra></extra>'
        )
    )
    fig.update_layout(
        hovermode='closest',
        title={'x': 0.5, 'xanchor': 'center'},
        legend={
            'title': {'text': 'Measure type'},
            'orientation': 'h',
            'yanchor': 'top',
            'y': -0.2,
            'xanchor': 'left',
            'x': 0
        },
        margin={'l': 30, 'r': 20, 't': 90, 'b': 130}
    )
    fig.update_xaxes(showgrid=True, gridcolor='rgba(255,255,255,0.12)')
    fig.update_yaxes(
        showgrid=True,
        gridcolor='rgba(255,255,255,0.12)',
        automargin=True
    )
    return [fig]

# Run the dashboard
if __name__=='__main__':
    app.run(debug=True)
