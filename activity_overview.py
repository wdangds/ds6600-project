import re

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import html
import dash_bootstrap_components as dbc
from sqlalchemy import text


TOPIC_KEYWORDS = {
    'Defense & foreign affairs': (
        'armed forces', 'defense', 'military', 'veteran', 'foreign', 'war',
        'national security', 'international', 'iran', 'ukraine', 'israel'
    ),
    'Health': (
        'health', 'medicare', 'medicaid', 'hospital', 'drug', 'disease',
        'patient', 'medical', 'mental health'
    ),
    'Economy & taxation': (
        'tax', 'business', 'economic', 'bank', 'financial', 'trade',
        'employment', 'worker', 'wage', 'inflation'
    ),
    'Agriculture & food': (
        'agriculture', 'farm', 'crop', 'food', 'forest', 'livestock',
        'rural'
    ),
    'Energy & environment': (
        'energy', 'climate', 'environment', 'oil', 'gas', 'uranium',
        'water', 'conservation', 'pollution'
    ),
    'Justice & public safety': (
        'crime', 'criminal', 'police', 'court', 'justice', 'firearm',
        'immigration', 'border', 'emergency', 'safety'
    ),
    'Government & elections': (
        'government', 'federal agency', 'election', 'congress', 'district of columbia',
        'postal', 'budget', 'appropriation', 'administration'
    ),
    'Education': (
        'education', 'school', 'student', 'college', 'university', 'teacher'
    ),
    'Infrastructure & transportation': (
        'transportation', 'highway', 'road', 'bridge', 'rail', 'airport',
        'infrastructure', 'shipping', 'vehicle'
    ),
    'Civil rights & social policy': (
        'civil rights', 'housing', 'family', 'child', 'disability', 'religious',
        'social security', 'community'
    )
}


def classify_bill_topic(title, summary=''):
    """Assign a transparent, keyword-based topic to one sponsored measure."""
    combined = re.sub(r'<[^>]+>', ' ', f'{title or ""} {summary or ""}').lower()
    scores = {
        topic: sum(combined.count(keyword) for keyword in keywords)
        for topic, keywords in TOPIC_KEYWORDS.items()
    }
    topic, score = max(scores.items(), key=lambda item: item[1])
    return topic if score else 'Other'


def percentile_rank(series, value):
    """Return a midrank percentile so tied representatives are treated fairly."""
    values = pd.to_numeric(series, errors='coerce').dropna()
    if values.empty:
        return 0.0
    below = (values < value).mean()
    tied = (values == value).mean()
    return 100 * (below + tied / 2)


def format_ordinal(value):
    number = int(round(value))
    if 10 <= number % 100 <= 20:
        suffix = 'th'
    else:
        suffix = {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th')
    return f'{number}{suffix}'


def _empty_figure(title, message):
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5,
        y=0.5,
        xref='paper',
        yref='paper',
        showarrow=False,
        font={'size': 16}
    )
    fig.update_layout(
        title={'text': title, 'x': 0.5, 'xanchor': 'center'},
        template='plotly_dark',
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        xaxis={'visible': False},
        yaxis={'visible': False},
        margin={'l': 30, 'r': 30, 't': 70, 'b': 40},
        height=390
    )
    return fig


def _style_figure(fig, height=430):
    fig.update_layout(
        template='plotly_dark',
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        title={'x': 0.5, 'xanchor': 'center'},
        margin={'l': 40, 'r': 25, 't': 80, 'b': 75},
        height=height
    )
    fig.update_xaxes(gridcolor='rgba(255,255,255,0.12)', automargin=True)
    fig.update_yaxes(gridcolor='rgba(255,255,255,0.12)', automargin=True)
    return fig


def _metric_card(label, value, detail):
    return dbc.Col(
        dbc.Card(
            dbc.CardBody([
                html.Div(label, className='text-uppercase small'),
                html.H3(value, className='mb-1'),
                html.Div(detail, className='small')
            ]),
            className='h-100'
        ),
        xs=12,
        sm=6,
        lg=3,
        className='mb-3'
    )


def _load_activity_data(engine, bioguide_id):
    params = {'bioguide_id': bioguide_id}

    member = pd.read_sql_query(text('''
        SELECT bioguide_id, full_name, chamber, state, party, district
        FROM members
        WHERE bioguide_id = :bioguide_id
    '''), con=engine, params=params).iloc[0]

    bills = pd.read_sql_query(text('''
        SELECT DISTINCT ON (bill_type, bill_number)
            actiondate, actiondesc, bill_type, bill_number, bill_title,
            text AS summary
        FROM bills
        WHERE bioguide_id = :bioguide_id
        ORDER BY bill_type, bill_number, actiondate DESC NULLS LAST,
                 updatedate DESC NULLS LAST
    '''), con=engine, params=params)

    committees = pd.read_sql_query(text('''
        SELECT DISTINCT
            cm.committee_code, c.committee_name, c.parent_code,
            c.subcommittee, c.chamber, cm.rank, cm.title
        FROM committee_members cm
        INNER JOIN committees c ON cm.committee_code = c.committee_code
        WHERE cm.bioguide_id = :bioguide_id
        ORDER BY c.subcommittee, cm.rank NULLS LAST, c.committee_name
    '''), con=engine, params=params)

    votes = pd.read_sql_query(text('''
        WITH member_map AS (
            SELECT DISTINCT icpsr, bioguide_id
            FROM crosswalk
            WHERE icpsr IS NOT NULL AND bioguide_id IS NOT NULL
        ), selected AS (
            SELECT icpsr
            FROM member_map
            WHERE bioguide_id = :bioguide_id
        )
        SELECT m.bioguide_id, m.full_name, m.party, vc.agree
        FROM vote_compare vc
        INNER JOIN selected s ON vc.icpsr_member = s.icpsr
        INNER JOIN member_map mm
            ON vc.icpsr_comparison_member = mm.icpsr
        INNER JOIN members m ON mm.bioguide_id = m.bioguide_id
        WHERE m.bioguide_id <> :bioguide_id
    '''), con=engine, params=params)

    spending = pd.read_sql_query(text('''
        WITH member_fec AS (
            SELECT DISTINCT fec_id
            FROM crosswalk
            WHERE bioguide_id = :bioguide_id AND fec_id IS NOT NULL
        )
        SELECT
            e.committee_name,
            e.support_oppose_indicator,
            SUM(e.expenditure_amount) AS amount
        FROM expenditures e
        INNER JOIN member_fec f ON e.fec_id = f.fec_id
        GROUP BY e.committee_name, e.support_oppose_indicator
        ORDER BY amount DESC
    '''), con=engine, params=params)

    terms = pd.read_sql_query(text('''
        SELECT DISTINCT congress, chamber, statecode, district
        FROM terms
        WHERE bioguide_id = :bioguide_id
        ORDER BY congress
    '''), con=engine, params=params)

    peers = pd.read_sql_query(text('''
        WITH bill_stats AS (
            SELECT
                bioguide_id,
                COUNT(DISTINCT (bill_type, bill_number)) AS sponsored,
                COUNT(DISTINCT (bill_type, bill_number)) FILTER (
                    WHERE actiondesc NOT LIKE 'Introduced%'
                ) AS advanced
            FROM bills
            GROUP BY bioguide_id
        ), committee_stats AS (
            SELECT bioguide_id, COUNT(DISTINCT committee_code) AS committees
            FROM committee_members
            GROUP BY bioguide_id
        )
        SELECT
            m.bioguide_id, m.chamber, m.party,
            COALESCE(b.sponsored, 0) AS sponsored,
            COALESCE(b.advanced, 0) AS advanced,
            COALESCE(c.committees, 0) AS committees
        FROM members m
        LEFT JOIN bill_stats b ON m.bioguide_id = b.bioguide_id
        LEFT JOIN committee_stats c ON m.bioguide_id = c.bioguide_id
    '''), con=engine)

    return member, bills, committees, votes, spending, terms, peers


def _build_metrics(member, bills, committees, terms, peers):
    sponsored = len(bills)
    advanced = int((~bills['actiondesc'].fillna('').str.startswith('Introduced')).sum())
    advanced_rate = 100 * advanced / sponsored if sponsored else 0
    congresses = terms['congress'].nunique()

    peer_group = peers[
        peers['party'].eq(member['party'])
        & peers['chamber'].eq(member['chamber'])
    ].copy()
    selected_peer = peers[peers['bioguide_id'].eq(member['bioguide_id'])].iloc[0]
    sponsored_percentile = percentile_rank(
        peer_group['sponsored'], selected_peer['sponsored']
    )

    return dbc.Row([
        _metric_card(
            'Sponsored measures',
            f'{sponsored:,}',
            f'{format_ordinal(sponsored_percentile)} percentile among party/chamber peers'
        ),
        _metric_card(
            'Advanced past introduction',
            f'{advanced:,}',
            f'{advanced_rate:.0f}% of sponsored measures'
        ),
        _metric_card(
            'Committee assignments',
            f'{committees["committee_code"].nunique():,}',
            'Includes committees and subcommittees'
        ),
        _metric_card(
            'Congresses served',
            f'{congresses:,}',
            f'Congress {int(terms["congress"].min())}–{int(terms["congress"].max())}'
            if congresses else 'No term history available'
        )
    ], className='g-3')


def _build_funnel(bills):
    if bills.empty:
        return _empty_figure(
            'Legislative progress', 'No sponsored legislation is available.'
        )

    action = bills['actiondesc'].fillna('')
    reported_or_further = ~action.str.startswith('Introduced')
    passed_or_further = action.isin({
        'Passed House', 'Passed Senate',
        'House agreed to Senate amendment', 'Public Law'
    })
    became_law = action.eq('Public Law')
    values = [len(bills), reported_or_further.sum(), passed_or_further.sum(), became_law.sum()]

    fig = go.Figure(go.Funnel(
        y=['Sponsored', 'Reported or further', 'Passed a chamber or further', 'Became law'],
        x=values,
        textinfo='value+percent initial',
        marker={'color': ['#268bd2', '#2aa198', '#b58900', '#859900']},
        hovertemplate='%{y}: %{x}<extra></extra>'
    ))
    fig.update_layout(title='Legislative progress')
    return _style_figure(fig)


def _build_peer_comparison(member, peers):
    peers = peers.copy()
    peers['advance_rate'] = np.where(
        peers['sponsored'] > 0,
        100 * peers['advanced'] / peers['sponsored'],
        0
    )
    group = peers[
        peers['party'].eq(member['party'])
        & peers['chamber'].eq(member['chamber'])
    ]
    selected = peers[peers['bioguide_id'].eq(member['bioguide_id'])].iloc[0]
    definitions = [
        ('Measures sponsored', 'sponsored', f'{int(selected["sponsored"]):,}'),
        ('Advancement rate', 'advance_rate', f'{selected["advance_rate"]:.0f}%'),
        ('Committee assignments', 'committees', f'{int(selected["committees"]):,}')
    ]
    rows = [
        {
            'metric': label,
            'percentile': percentile_rank(group[column], selected[column]),
            'value': display
        }
        for label, column, display in definitions
    ]
    comparison = pd.DataFrame(rows)
    chamber = 'House' if member['chamber'] == 'House of Representatives' else member['chamber']
    title = f'Peer standing<br><sup>Compared with {member["party"]} {chamber} members</sup>'

    fig = px.bar(
        comparison,
        x='percentile',
        y='metric',
        orientation='h',
        text=comparison['percentile'].map(format_ordinal),
        custom_data=['value'],
        range_x=[0, 100],
        labels={'percentile': 'Percentile', 'metric': ''},
        title=title
    )
    fig.update_traces(
        marker_color='#2aa198',
        textposition='outside',
        hovertemplate='%{y}<br>Percentile: %{x:.0f}<br>Value: %{customdata[0]}<extra></extra>'
    )
    fig.add_vline(x=50, line_dash='dot', line_color='rgba(255,255,255,0.55)')
    return _style_figure(fig)


def _build_committee_table(committees):
    heading = html.H4('Committee influence', className='mt-3')
    if committees.empty:
        return html.Div([heading, html.P('No committee assignments are available.')])

    display = committees.copy()
    display['Assignment'] = np.where(
        display['subcommittee'].fillna(False).astype(bool),
        'Subcommittee',
        'Full committee'
    )
    display['Role'] = display['title'].fillna('Member')
    display['Rank'] = display['rank'].apply(
        lambda value: '' if pd.isna(value) else str(int(value))
    )
    display = display[['committee_name', 'Assignment', 'Role', 'Rank']]
    display.columns = ['Committee', 'Assignment', 'Role', 'Rank']

    leadership = committees['title'].notna().sum()
    context = f'{len(display)} assignments · {leadership} leadership roles recorded'
    table = dbc.Table.from_dataframe(
        display,
        striped=True,
        hover=True,
        responsive=True,
        size='sm'
    )
    return html.Div([heading, html.P(context, className='small'), table])


def _build_topics(bills):
    if bills.empty:
        return _empty_figure('Sponsored-legislation topics', 'No bill topics are available.')

    topics = bills.apply(
        lambda row: classify_bill_topic(row['bill_title'], row['summary']),
        axis=1
    ).value_counts().rename_axis('topic').reset_index(name='measures')
    topics = topics.sort_values('measures').tail(8)
    fig = px.bar(
        topics,
        x='measures',
        y='topic',
        orientation='h',
        text='measures',
        title='Sponsored-legislation topics<br><sup>Inferred from titles and summaries</sup>',
        labels={'measures': 'Measures', 'topic': ''}
    )
    fig.update_traces(
        marker_color='#268bd2',
        textposition='outside',
        hovertemplate='%{y}: %{x} measures<extra></extra>'
    )
    return _style_figure(fig)


def _build_voting_relationships(member, votes):
    if votes.empty:
        return _empty_figure('Voting relationships', 'No voting-comparison data is available.')

    votes = votes.drop_duplicates('bioguide_id').copy()
    votes['agreement_pct'] = 100 * votes['agree']
    same_party = votes.loc[votes['party'].eq(member['party']), 'agreement_pct'].mean()
    other_party = votes.loc[~votes['party'].eq(member['party']), 'agreement_pct'].mean()

    least = votes.nsmallest(5, 'agreement_pct').assign(relationship='Least aligned')
    most = votes.nlargest(5, 'agreement_pct').assign(relationship='Most aligned')
    relationships = pd.concat([least, most]).drop_duplicates('bioguide_id')
    relationships = relationships.sort_values('agreement_pct')

    fig = px.bar(
        relationships,
        x='agreement_pct',
        y='full_name',
        color='relationship',
        orientation='h',
        text=relationships['agreement_pct'].map(lambda x: f'{x:.0f}%'),
        custom_data=['party'],
        color_discrete_map={
            'Most aligned': '#2aa198',
            'Least aligned': '#dc322f'
        },
        title=(
            'Voting relationships'
            f'<br><sup>Same-party average {same_party:.0f}% · '
            f'Other-party average {other_party:.0f}%</sup>'
        ),
        labels={
            'agreement_pct': 'Roll-call agreement',
            'full_name': '',
            'relationship': ''
        },
        range_x=[0, 100]
    )
    fig.update_traces(
        textposition='outside',
        hovertemplate='%{y}<br>%{customdata[0]}<br>Agreement: %{x:.1f}%<extra></extra>'
    )
    fig.update_layout(
        legend={'orientation': 'h', 'y': -0.22, 'x': 0},
        showlegend=True
    )
    return _style_figure(fig, height=500)


def _build_spending(spending):
    if spending.empty:
        return _empty_figure(
            'Independent expenditures',
            'No supporting or opposing independent expenditures are available.'
        )

    spending = spending.copy()
    spending['position'] = spending['support_oppose_indicator'].map({
        'S': 'Support', 'O': 'Oppose'
    }).fillna('Unspecified')
    totals = spending.groupby('committee_name')['amount'].sum().nlargest(10)
    spending = spending[spending['committee_name'].isin(totals.index)].copy()
    spending['display_name'] = spending['committee_name'].map(
        lambda name: name if len(name) <= 42 else name[:39] + '…'
    )
    order = totals.sort_values().index
    display_order = [
        spending.loc[spending['committee_name'].eq(name), 'display_name'].iloc[0]
        for name in order
    ]
    support = spending.loc[spending['position'].eq('Support'), 'amount'].sum()
    oppose = spending.loc[spending['position'].eq('Oppose'), 'amount'].sum()

    fig = px.bar(
        spending,
        x='amount',
        y='display_name',
        color='position',
        orientation='h',
        category_orders={'display_name': display_order},
        custom_data=['committee_name'],
        color_discrete_map={'Support': '#2aa198', 'Oppose': '#dc322f'},
        title=(
            'Top independent spenders'
            f'<br><sup>Support ${support:,.0f} · Oppose ${oppose:,.0f}</sup>'
        ),
        labels={'amount': 'Expenditure amount', 'display_name': '', 'position': ''}
    )
    fig.update_traces(
        hovertemplate='%{customdata[0]}<br>%{fullData.name}: $%{x:,.0f}<extra></extra>'
    )
    fig.update_xaxes(tickprefix='$', tickformat=',.2s')
    fig.update_layout(legend={'orientation': 'h', 'y': -0.22, 'x': 0})
    return _style_figure(fig, height=500)


def _build_career_timeline(terms):
    if terms.empty:
        return _empty_figure('Congressional career', 'No term history is available.')

    terms = terms.copy()
    terms['start_year'] = 1789 + 2 * (terms['congress'].astype(int) - 1)
    terms['end_year'] = terms['start_year'] + 2
    terms['start'] = pd.to_datetime(terms['start_year'].astype(str) + '-01-03')
    terms['end'] = pd.to_datetime(terms['end_year'].astype(str) + '-01-03')
    terms['district_label'] = terms['district'].apply(
        lambda value: 'At-large / statewide' if pd.isna(value) else f'District {int(value)}'
    )

    fig = px.timeline(
        terms,
        x_start='start',
        x_end='end',
        y='chamber',
        color='statecode',
        custom_data=['congress', 'statecode', 'district_label'],
        title='Congressional career',
        labels={'chamber': '', 'statecode': 'State'}
    )
    fig.update_traces(
        hovertemplate=(
            'Congress %{customdata[0]}<br>'
            '%{customdata[1]} · %{customdata[2]}<extra></extra>'
        )
    )
    fig.update_layout(legend={'orientation': 'h', 'y': -0.3, 'x': 0})
    fig.update_xaxes(title='Years served')
    return _style_figure(fig, height=360)


def build_activity_overview(engine, bioguide_id):
    """Load one member's data and return every Activity Overview component."""
    member, bills, committees, votes, spending, terms, peers = _load_activity_data(
        engine, bioguide_id
    )
    return (
        _build_metrics(member, bills, committees, terms, peers),
        _build_funnel(bills),
        _build_peer_comparison(member, peers),
        _build_committee_table(committees),
        _build_topics(bills),
        _build_voting_relationships(member, votes),
        _build_spending(spending),
        _build_career_timeline(terms)
    )
