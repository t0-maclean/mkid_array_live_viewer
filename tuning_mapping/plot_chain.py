"""Render a provisional mapping diagnostic from the derived reference chain."""
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def plot(report_path, geometry_path):
    report=json.loads(Path(report_path).read_text()); geo=json.loads(Path(geometry_path).read_text())
    rows=[r for r in report['search_mapping'] if 'gds_resonator_id' in r]
    science=[r for r in geo['resonators'] if r['role']=='science']
    fig,axes=plt.subplots(3,1,figsize=(12,11),layout='constrained')
    ax=axes[0];ax.scatter([p['x_um']/1000 for p in science],[p['y_um']/1000 for p in science],s=22,color='#cbd5db',label='Unassigned GDS positions')
    points=ax.scatter([r['x_um']/1000 for r in rows],[r['y_um']/1000 for r in rows],
        c=[r['search_frequency_hz']/1e6 for r in rows],s=24,cmap='viridis',label='Provisional associations')
    ax.set(xlim=(0,25),ylim=(0,10),xlabel='Native GDS x (mm)',ylabel='Native GDS y (mm)',aspect='equal')
    fig.colorbar(points,ax=ax,label='Netanal centre (MHz)');ax.legend(fontsize=8,loc='upper right')
    ax=axes[1];ax.scatter([r['search_frequency_hz']/1e6 for r in rows],[r['residual_hz']/1e6 for r in rows],s=12)
    ax.axhline(0,color='grey',lw=1);ax.set(xlabel='Netanal centre (MHz)',ylabel='Measured − scaled geometry (MHz)')
    ax=axes[2];ax.scatter([r['search_frequency_hz']/1e6 for r in rows],[r['sensitivity_same_assignment_fraction'] for r in rows],s=12,color='#ab6630')
    ax.set(ylim=(0,1.05),xlabel='Netanal centre (MHz)',ylabel='Same assignment / 21 trials',title='Sensitivity diagnostic — not an identification probability')
    summary=report['summary']
    fig.suptitle(f"CRS 0162 · module 2 · {summary['catalog_linked']} linked tuning entries\n"
                 f"Provisional GDS identities; crossings ignored; {summary['unassigned_gds_positions']} unassigned positions are not confirmed misses")
    fig.savefig(Path(report_path).with_name('mapping_overview.png'),dpi=140)
    plt.close(fig)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('report');p.add_argument('geometry');a=p.parse_args();plot(a.report,a.geometry)
