
from aurion.contract_tools import make_contract

def studio_demo_contract(order_id):
    # Require order file exists, require demo output exists
    return make_contract(
        contract_id=f"studio_demo_{order_id}",
        goal="studio demo contract",
        validation_set=["file_exists:order.json"],
        success_criteria=["file_exists:demo.json"],
    )

def studio_full_contract(order_id):
    return make_contract(
        contract_id=f"studio_full_{order_id}",
        goal="studio full contract",
        validation_set=["file_exists:payment.json"],
        success_criteria=["file_exists:full.json"],
    )
